# -*- coding: utf-8 -*-
"""从真实布局文件核对每次替换前后的原件、失败清理、迁移和重试。"""

import json
import os
from tempfile import NamedTemporaryFile, TemporaryDirectory
from unittest.mock import patch

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import LayoutPersistence, PanelPlacement, WorkspaceLayout
from tests._layout_interleaving import overlapping_writes


class AtomicSave(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"多窗口 配置"/"工作区.json"
        self.path.parent.mkdir()
        self.neighbor = self.path.with_name("侧栏.json")
        self.neighbor.write_bytes(b"other")
        self.old = b'{"workspace_id":"original","layout_version":1}\n'
        self.new = WorkspaceLayout("实验台")
        self.new.add_panel(PanelPlacement("工具", area="float", floating_geometry=(-780, 100, 610, 325)))
        self.new.set_active_panel("工具")
        self.new.set_split_tree({"方向": "上下", "sizes": [3, 1]})

    def check_directory(self, present):
        names = {self.neighbor.name}
        if present:
            names.add(self.path.name)
        self.assertEqual(set(p.name for p in self.path.parent.iterdir()), names)
        self.assertEqual(self.neighbor.read_bytes(), b"other")

    def test_replace_failure_and_retry(self):
        # 模拟宿主文件锁。到达替换边界时，临时文件应完整，目标仍是原字节。
        def deny(src, dst):
            src, dst = Path(src), Path(dst)
            self.assertEqual(dst, self.path)
            self.assertNotEqual(src, dst)
            self.assertEqual(src.parent, dst.parent)
            self.assertEqual(dst.read_bytes() if dst.exists() else None, expected)
            payload = json.loads(src.read_bytes())
            self.assertEqual(payload["workspace_id"], "实验台")
            self.assertEqual(payload["panels"][0]["floating_geometry"], [-780, 100, 610, 325])
            raise PermissionError("模拟目标正在使用")

        for expected in (None, self.old):
            with self.subTest(existing=expected is not None):
                if expected is not None:
                    self.path.write_bytes(expected)
                with patch.object(os, "replace", side_effect=deny) as replace:
                    with self.assertRaisesRegex(PermissionError, "模拟目标"):
                        LayoutPersistence.save(self.path, self.new)
                    replace.assert_called_once()
                self.check_directory(expected is not None)
                if expected:
                    self.assertEqual(self.path.read_bytes(), expected)
                    old, notes = LayoutPersistence.load(self.path)
                    self.assertEqual((old.workspace_id, notes), ("original", ()))
                for _ in range(2):
                    self.assertEqual(LayoutPersistence.save(self.path, self.new), self.path)
                    self.check_directory(True)
                    current, notes = LayoutPersistence.load(self.path)
                    self.assertEqual(notes, ())
                    self.assertEqual(current.panel_ids, ("工具",))
                    self.assertEqual(current.active_panel, "工具")
                    self.assertEqual(current.panel("工具").floating_geometry, (-780, 100, 610, 325))
                    self.assertEqual(current.split_tree, {"方向": "上下", "sizes": [3, 1]})

    def test_temporary_windows_lock(self):
        for code in (5, 32, 33):
            with self.subTest(winerror=code):
                replace = os.replace
                self.path.write_bytes(self.old)
                error = PermissionError("临时占用")
                error.winerror = code
                attempts = []
                def retry(src, dst):
                    self.assertEqual(Path(dst).read_bytes(), self.old)
                    attempts.append(Path(src))
                    self.assertEqual(json.loads(Path(src).read_bytes())["workspace_id"], "实验台")
                    if len(attempts) < 3:
                        raise error
                    return replace(src, dst)
                with patch.object(os, "replace", retry), patch("time.sleep") as sleep:
                    self.assertEqual(LayoutPersistence.save(self.path, self.new), self.path)
                    self.assertEqual(sleep.call_count, 2)
                self.assertEqual((len(attempts), len(set(attempts))), (3, 1))
                self.assertEqual(LayoutPersistence.load(self.path)[0].workspace_id, "实验台")
                self.check_directory(True)

    def test_persistent_lock_and_unrelated_failure(self):
        for code, limit in [(5, 4), (32, 4), (33, 4), (19, 1), (None, 1)]:
            with self.subTest(winerror=code):
                error = PermissionError("持续占用")
                if code is not None:
                    error.winerror = code
                self.path.write_bytes(self.old)
                with patch.object(os, "replace", side_effect=error) as attempt, patch("time.sleep") as sleep:
                    with self.assertRaises(PermissionError) as caught:
                        LayoutPersistence.save(self.path, self.new)
                    self.assertIs(caught.exception, error)
                    self.assertEqual((attempt.call_count, sleep.call_count), (limit, limit-1))
                    self.assertLessEqual(sum(c.args[0] for c in sleep.call_args_list), 0.015)
                self.assertEqual(self.path.read_bytes(), self.old)
                self.check_directory(True)

    def test_overlapping_independent_targets(self):
        observed = []
        self.assertEqual(overlapping_writes(same_path=False, observations=observed), ("甲", "成功", "乙"))
        self.assertEqual(observed, [
            ("原件", "原件", "甲", None), ("原件", "原件", "甲", "乙"),
            ("甲", "原件", None, "乙"), ("甲", "乙", None, None),
        ])

    def test_concurrent_publication_same_target(self):
        observed = []
        self.assertEqual(overlapping_writes(same_path=True, observations=observed), ("甲", "成功", "乙"))
        self.assertEqual(observed, [
            ("原件", "原件", "甲", None), ("原件", "原件", "甲", "乙"),
            ("甲", "甲", None, "乙"), ("乙", "乙", None, None),
        ])

    def test_failed_replace_leaves_other_publication_ready(self):
        # 甲调用系统替换时乙已开始写入。乙成功，甲随后失败，不能回滚乙。
        replace = os.replace
        sources = []
        def interleave(src, dst):
            sources.append(Path(src))
            if len(sources) == 1:
                LayoutPersistence.save(self.path, WorkspaceLayout("乙"))
                self.assertEqual(json.loads(Path(src).read_bytes())["workspace_id"], "实验台")
                raise PermissionError("甲被拒绝")
            self.assertNotEqual(sources[0], sources[1])
            return replace(src, dst)
        with patch.object(os, "replace", interleave):
            with self.assertRaisesRegex(PermissionError, "甲被拒绝"):
                LayoutPersistence.save(self.path, self.new)
        self.assertEqual(len(sources), 2)
        self.assertEqual(LayoutPersistence.load(self.path)[0].workspace_id, "乙")
        self.check_directory(True)

    def test_partial_write(self):
        self.path.write_bytes(self.old)

        def partial_file(*args, **kwargs):
            stream = NamedTemporaryFile(*args, **kwargs)
            write = stream.write

            def interrupt(text):
                write(text[:4])
                stream.flush()
                self.assertGreater(Path(stream.name).stat().st_size, 0)
                raise OSError("模拟写入中断")

            stream.write = interrupt
            return stream

        with patch("InstructionX_UIKit.desktop.persistence.NamedTemporaryFile", partial_file):
            with self.assertRaisesRegex(OSError, "写入中断"):
                LayoutPersistence.save(self.path, self.new)
        self.assertEqual(self.path.read_bytes(), self.old)
        self.check_directory(True)
        LayoutPersistence.save(self.path, self.new)
        self.assertEqual(json.loads(self.path.read_bytes())["active_panel"], "工具")
        self.check_directory(True)

    def test_migration_has_no_write_side_effect(self):
        original = b'{"layout_version": 0, "panels": [{"id": "host"}]}'
        self.path.write_bytes(original)

        def fail(old):
            old["panels"].clear()
            raise RuntimeError("迁移被中断")

        invalid, notes = LayoutPersistence.load(self.path, migrations={0: fail})
        self.assertIsNone(invalid)
        self.assertIn("迁移被中断", str(notes))

        def migrate(old):
            # 省略版本，让加载器按公开约定推进一个版本。
            return {"workspace_id": old["workspace_id"], "active_panel": "host",
                    "panels": [{"panel_id": v["id"]} for v in old["panels"]]}

        current, notes = LayoutPersistence.load(self.path, workspace_id="fallback", migrations={0: migrate})
        self.assertEqual(notes, ())
        self.assertEqual(current.workspace_id, "fallback")
        self.assertEqual(current.active_panel, "host")
        self.assertEqual(current.layout_version, 1)
        self.assertEqual(self.path.read_bytes(), original)
        self.check_directory(True)

    def test_versions_and_legacy_fields(self):
        for key in ("layout_version", "version"):
            for value in ("1", 1, 1.0, " 1 "):
                with self.subTest(key=key, value=value):
                    self.path.write_text(json.dumps({key: value}), encoding="utf8")
                    restored, notes = LayoutPersistence.load(self.path)
                    self.assertEqual((restored.layout_version, notes), (1, ()))
            for value in (True, False, 1.25, 0.5, None, float("nan"), float("inf"), "1.2", [1]):
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        WorkspaceLayout.from_dict({key: value})
                    raw = json.dumps({key: value}).encode()
                    self.path.write_bytes(raw)
                    called = []
                    layout, notes = LayoutPersistence.load(self.path, migrations={0: called.append})
                    self.assertEqual(called, [], "无效版本不应被截断后交给旧版迁移")
                    self.assertIsNone(layout)
                    self.assertTrue(notes)
                    self.assertEqual(self.path.read_bytes(), raw)

    def test_migration_checks_returned_version(self):
        legacy = b'{"layout_version":0}'
        self.path.write_bytes(legacy)
        for value in (True, False, 1.75, None, 0, 2, float("inf"), "3"):
            with self.subTest(value=value):
                calls = []
                def return_version(old):
                    calls.append(old["layout_version"])
                    return {"version": value}
                result, notes = LayoutPersistence.load(self.path, migrations={0: return_version})
                self.assertEqual(calls, [0])
                self.assertIsNone(result)
                self.assertTrue(notes)
                self.assertEqual(self.path.read_bytes(), legacy)

    def test_decode_limits(self):
        for value in ("1" * 6000, "[" * 3000 + "]" * 3000):
            raw = ('{"layout_version":' + value + '}').encode()
            self.path.write_bytes(raw)
            restored, notes = LayoutPersistence.load(self.path)
            self.assertIsNone(restored)
            self.assertTrue(notes)
            self.assertEqual(self.path.read_bytes(), raw)

    def test_each_overflow_coordinate_is_local(self):
        for i in range(4):
            for number in (float("inf"), float("-inf"), float("nan")):
                with self.subTest(index=i, number=number):
                    xywh = [-1800, -15, 640, 480]
                    xywh[i] = number
                    panel = {"panel_id": "无效", "area": "float", "floating_geometry": xywh}
                    with self.assertRaises(ValueError):
                        PanelPlacement.from_dict(panel)
                    restored = WorkspaceLayout.from_dict({
                        "panels": [{"panel_id": "左"}, panel, {"panel_id": "右"}],
                        "active_panel": "右", "dock_state": "stale",
                    })
                    self.assertEqual(restored.panel_ids, ("左", "右"))
                    self.assertEqual(restored.active_panel, "右")
                    self.assertEqual(len(restored.diagnostics), 1)
                    self.assertNotIn("dock_state", restored.to_dict())

    def test_corrupt_entries_are_local(self):
        for damaged in (None, {}, {"panel_id": "one"}, {"panel_id": "broken", "area": "float"},
                        {"panel_id": "broken", "area": "float", "floating_geometry": [0, 2, 0, 0]}):
            with self.subTest(panel=damaged):
                payload = {"layout_version": 1, "dock_state": "stale", "active_panel": "broken",
                           "panels": [{"panel_id": "one", "area": "left"}, damaged, {"panel_id": "two"}]}
                raw = json.dumps(payload).encode()
                self.path.write_bytes(raw)
                result, notes = LayoutPersistence.load(self.path)
                self.assertTrue(notes)
                self.assertEqual(result.panel_ids, ("one", "two"))
                self.assertEqual(result.panel("one").area, "left")
                self.assertIsNone(result.active_panel)
                self.assertNotIn("dock_state", result.to_dict())
                self.assertEqual(self.path.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main(verbosity=2)
