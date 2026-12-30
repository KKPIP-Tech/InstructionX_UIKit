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

    def test_capture_revisions(self):
        """已合并的两个分支对可采集，错误分支、过期提交或源码分歧均不可冒充。"""
        from tests.perf.medical_capture import _capture_revisions

        def read(branch, source, head="tip", base="src", changed=""):
            commands = {
                ("branch", "--show-current"): branch,
                ("rev-parse", f"refs/heads/{source}", f"refs/heads/{branch or 'uniform_test'}", "HEAD"):
                    f"src\ntip\n{head}",
                ("merge-base", "src", "tip"): base,
                ("diff", "--name-only", "--ignore-submodules=none", "src", "tip", "--", ".", ":(exclude)tests"):
                    changed,
            }
            return _capture_revisions(lambda *args: commands[args])

        for branch, source in (("uniform_test", "uniform_style"), ("test", "dev")):
            with self.subTest(branch=branch):
                self.assertEqual(read(branch, source), ("src", "tip"))
                with self.assertRaisesRegex(RuntimeError, "合入"):
                    read(branch, source, base="older")
                with self.assertRaisesRegex(RuntimeError, "目录外"):
                    read(branch, source, changed="demo/main_window.py")
        self.assertEqual(read("", "uniform_style"), ("src", "tip"))
        with self.assertRaisesRegex(RuntimeError, "测试分支的最新提交"):
            read("", "uniform_style", head="older")
        with self.assertRaisesRegex(RuntimeError, "实窗采集"):
            read("dev", "dev")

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

    def test_parallel_plan(self):
        plan = list(sorted(desktop.DESKTOP | desktop.UHD | desktop.EXTRA | desktop.EXHIBITS | desktop.READ_ALL))
        shared, exclusive = desktop.schedule(plan, 4)
        self.assertEqual(set(shared), desktop.SHARED)
        self.assertLessEqual(set(desktop.LONG_RUNS), set(shared))
        self.assertEqual(shared[:len(desktop.LONG_RUNS)], list(desktop.LONG_RUNS))
        self.assertCountEqual(shared + exclusive, plan)
        self.assertLessEqual({"demo_component_workbench", "spatial_timeline", "canvas_gallery_window",
                              "chart_atlas_motion", "loading_window_activity", "spatial_lod_pixels",
                              "spatial_wall", "spatial_gallery_demo", "viewport_activity",
                              "mermaid_standalone_real"}, set(exclusive))
        self.assertEqual(desktop.schedule(plan, 1), ([], plan))
        self.assertEqual(desktop.schedule(["future"], 4), ([], ["future"]))
        for items, jobs in (([], 3), (plan, 0), (plan, -1), (plan + plan, 4)):
            with self.assertRaises(ValueError):
                desktop.schedule(items, jobs)

    def test_parallel_isolation_and_failure(self):
        """独立脚本在屏障前必须同时存活，独占项等两者退出。只接受一次真实执行。"""
        independent = ["chart_grid3d", "chart_edges3d"]
        plan = ["viewport_activity", *independent, "demo_component_workbench"]
        # 用专属目录中的握手文件记录真实进程重叠，不依赖机器速度估测。
        for i, name in enumerate(independent):
            self.save(name, f"""import os, time
from pathlib import Path
out = Path(os.environ["IX_CHART_EVIDENCE"])
assert out.name == {name!r}
assert os.environ["TEMP"] == os.environ["TMP"] == os.environ["TMPDIR"]
tmp = Path(os.environ["TEMP"])
(tmp / "本次独占").touch(exist_ok=False)
(out / "临时目录").write_text(str(tmp), encoding="utf8")
(out / "进入").touch(exist_ok=False)
peer = out.parent / {independent[1 - i]!r}
deadline = time.monotonic() + 15
while not (peer / "进入").exists():
    assert time.monotonic() < deadline
    time.sleep(0.01)
print("两进程同时运行")
raise SystemExit({13 if i else 0})
""")
        for name in (plan[0], plan[-1]):
            self.save(name, f"""import os
from pathlib import Path
out = Path(os.environ["IX_CHART_EVIDENCE"])
assert out.name == {name!r}
for item in {independent!r}:
    assert (out.parent/item/"result.json").is_file()
if out.name == 'demo_component_workbench':
    assert (out.parent/'viewport_activity'/'result.json').is_file()
print("单独执行")
""")
        original = dict(self.env)
        with redirect_stdout(StringIO()):
            rows = desktop.execute(plan, self.root, self.root, self.env, 2)
        self.assertEqual(original, self.env)
        self.assertEqual([row["name"] for row in rows], [desktop.script(name) for name in plan])
        self.assertEqual([row["returncode"] for row in rows], [0, 0, 13, 0])
        self.assertEqual([row["passed"] for row in rows], [True, True, False, True])
        folders = {Path((self.root/name/"临时目录").read_text(encoding="utf8")) for name in independent}
        self.assertEqual(len(folders), 2)
        self.assertFalse(any(path.exists() for path in folders))
        for name, row in zip(plan, rows, strict=True):
            self.assertEqual(json.loads((self.root/name/"result.json").read_bytes()), row)

    def test_parallel_limit(self):
        from threading import Barrier, Lock

        group = ["chart_grid3d", "chart_edges3d", "chart_slices3d", "chart_volume3d"]
        counter = Barrier(2, timeout=10)
        lock = Lock()
        running = set()
        peak = []

        def launch(name, *args, **kw):
            with lock:
                running.add(name)
                peak.append(len(running))
            counter.wait()
            with lock:
                running.remove(name)
            return {"name": desktop.script(name), "passed": True}

        with patch.object(desktop, "run_one", launch), redirect_stdout(StringIO()):
            rows = desktop.execute(group, self.root, self.root, self.env, 2)
        self.assertEqual(len(rows), 4)
        self.assertEqual(max(peak), 2)
        self.assertFalse(running)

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

    def test_timeout_cleanup_error(self):
        from tools import run_test_wall as wall

        def fail(child):
            wall_stop(child)
            raise RuntimeError("回收失败对照")

        wall_stop = wall.stop_test_process
        self.save("chart_grid3d", "import time\nprint('启动')\ntime.sleep(15)")
        with patch.object(wall, "stop_test_process", side_effect=fail):
            row = desktop.run_one("chart_grid3d", self.root, self.root, self.env, timeout=2)
        path = self.root / "chart_grid3d"
        self.assertEqual(json.loads((path / "result.json").read_bytes()), row)
        self.assertTrue(row["timed_out"])
        self.assertEqual(row["returncode"], 124)
        self.assertFalse(row["passed"])
        text = (path / "process.log").read_text("utf8")
        self.assertIn("回收失败对照", text)
        self.assertIn("启动", text)

    def test_timeout_descendants(self):
        from tests._test_descendants import check_released, script

        self.save("chart_grid3d", script())
        row = desktop.run_one("chart_grid3d", self.root, self.root, self.env, timeout=3)
        self.assertTrue(row["timed_out"])
        self.assertEqual(row["returncode"], 124)
        self.assertFalse(row["passed"])
        check_released(self.root)
        self.assertIn("等待超时", (self.root/"chart_grid3d"/"process.log").read_text("utf8"))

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
