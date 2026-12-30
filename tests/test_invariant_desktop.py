# -*- coding: utf-8 -*-
"""用本地临时脚本验证实窗计划、输入校验、退出状态和原始日志，不依赖显卡。"""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import run_desktop_checks as desktop
from tests.run_invariants import main as launch


class DesktopChecks(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.scripts = self.root / "tests"
        self.scripts.mkdir()
        self.env = dict(os.environ, PYTHONIOENCODING="utf-8")

    def save(self, name, text):
        (self.root / desktop.script(name)).write_text(text, encoding="utf-8")

    def test_whole_internal_and_partial(self):
        report = dict(skipped={"tests/test_blueprint_drag_native.py": "窗口"},
                      notices={"tests/test_chart_grid3d.py": {"skipped": 1},
                               "tests/test_viewport_activity.py": {"partial": ["桌面"]},
                               "tests/test_invariant_known.py": {"expected failures": 1},
                               "tests/test_unknown.py": {"partial": ["其他"]}})
        tasks, other = desktop.make_plan(report)
        self.assertEqual(set(tasks), {"blueprint_drag_native", "chart_grid3d", "viewport_activity",
                                      "chart_atlas_hover", "chart_atlas_recovery"})
        self.assertEqual(other, ["tests/test_invariant_known.py", "tests/test_unknown.py"])
        with self.assertRaises(ValueError):
            desktop.make_plan(dict(skipped={}, notices={}))
        self.assertTrue(desktop.CLIENT <= desktop.DESKTOP)
        for name in desktop.DESKTOP | desktop.EXTRA:
            self.assertTrue((ROOT / desktop.script(name)).is_file(), name)
        with self.assertRaises(ValueError):
            desktop.run_one("../other", self.root, self.root, self.env)

    def test_explicit_devices_and_inputs(self):
        items = desktop.REAL | desktop.WINDOWS | desktop.UHD | desktop.READ_ALL | desktop.EXHIBITS
        self.assertTrue(all((ROOT / desktop.script(n)).is_file() for n in items))
        report = dict(skipped={}, notices={desktop.script(n): {"partial": ["复测"]} for n in items},
                      no_samples=True)
        ordinary, remaining = desktop.make_plan(report)
        self.assertEqual(set(ordinary), desktop.REAL | desktop.WINDOWS | desktop.EXTRA)
        self.assertEqual(set(remaining), {desktop.script(n) for n in items - set(ordinary)})
        with self.assertRaisesRegex(ValueError, "无样本"):
            desktop.make_plan(report, spatial_samples=True)
        tasks, other = desktop.make_plan(dict(report, no_samples=False), uhd=True, spatial_samples=True)
        self.assertEqual(set(tasks), items | desktop.EXTRA)
        self.assertFalse(other)
        self.env["UIKIT_REAL"] = "stale"
        for name, args in (("scene_graph_chart", []), ("spatial_guides", ["--desktop"]),
                           ("spatial_lod_pixels", ["--desktop"]), ("spatial_gallery", ["--full"]),
                           ("spatial_wall", ["--desktop", "--cycles", "8", "--out", str(self.root / "spatial_wall")])):
            real = "1" if name == "scene_graph_chart" else None
            self.save(name, f"import os,sys\nassert sys.argv[1:] == {args!r}\n"
                            f"assert os.environ.get('UIKIT_REAL') == {real!r}\nprint('确认')\n")
            row = desktop.run_one(name, self.root, self.root, self.env)
            self.assertTrue(row["passed"], name)
            self.assertEqual(row["real"], real is not None)
        self.assertEqual(self.env["UIKIT_REAL"], "stale")

    def test_proofs_and_switches(self):
        self.save("blueprint_drag_native", "print('[跳过] 需要真实窗口')")
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(launch(["--full"], root=self.root), 0)
        base, = (self.root / "temp" / "invariant-runs").iterdir()
        original = desktop.verify_run(base, self.root)
        self.assertEqual(original["total"], 1)
        with patch.object(desktop, "revision", return_value={"commit": "elsewhere"}):
            with self.assertRaisesRegex(ValueError, "不同版本"):
                desktop.verify_run(base, self.root)
        raw = (base / "wall.log").read_bytes()
        (base / "wall.log").write_bytes(raw+b"\n")
        with self.assertRaisesRegex(ValueError, "原始文件"):
            desktop.verify_run(base, self.root)
        (base / "wall.log").write_bytes(raw)
        for change in (dict(no_samples=True), dict(jobs=99), dict(elapsed_seconds=12345.), dict(wall_exit=1)):
            with self.subTest(change=change):
                (base / "audit.json").write_text(json.dumps(dict(original, **change)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "不一致"):
                    desktop.verify_run(base, self.root)
        (base / "audit.json").write_text(json.dumps(dict(original, skipped={})), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "不一致"):
            desktop.verify_run(base, self.root)

    def test_process_and_empty_records(self):
        for name, code, passed in (
            ("blueprint_drag_native", "import sys\nassert sys.argv[1:] == ['--client']\nprint('完成')", True),
            ("viewport_activity", "print('[跳过] 桌面')", False),
            ("chart_gallery_native", "print('没有生成图表文件')", False),
            ("media_texture", "print('Ran 1 test in 0.1s\\nOK (skipped=1)')", False),
            ("chart_scissor3d", "raise SystemExit(13)", False),
            ("loading_window_activity", "print('Traceback (most recent call last):')", False),
        ):
            with self.subTest(name=name):
                self.save(name, code)
                row = desktop.run_one(name, self.root, self.root, self.env)
                self.assertEqual(row["passed"], passed)
                self.assertTrue((self.root / name / "process.log").exists())
                self.assertEqual(json.loads((self.root / name / "result.json").read_bytes()), row)
        self.save("page_switch_real", "import time\ntime.sleep(30)")
        timeout = desktop.run_one("page_switch_real", self.root, self.root, self.env, timeout=.15)
        self.assertTrue(timeout["timed_out"])
        self.assertEqual(timeout["returncode"], 124)
        self.assertFalse(timeout["passed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
