# -*- coding: utf-8 -*-
"""从真实布局文件核对每次替换前后的原件、失败清理、迁移和重试。"""

import json
import os
from tempfile import TemporaryDirectory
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

    def test_overlapping_independent_targets(self):
        observed = []
        self.assertEqual(overlapping_writes(same_path=False, observations=observed), ("甲", "成功", "乙"))
        self.assertEqual(observed, [
            ("原件", "原件", "甲", None), ("原件", "原件", "甲", "乙"),
            ("甲", "原件", None, "乙"), ("甲", "乙", None, None),
        ])

    def test_partial_write(self):
        write = Path.write_text
        self.path.write_bytes(self.old)

        def interrupt(path, text, *args, **kwargs):
            write(path, text[:4], *args, **kwargs)
            raise OSError("模拟写入中断")

        with patch.object(Path, "write_text", interrupt):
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
