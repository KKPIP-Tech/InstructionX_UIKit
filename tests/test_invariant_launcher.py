# -*- coding: utf-8 -*-
"""用临时脚本验证专项入口、全量范围、样本隔离和原始证据保留。"""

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

from tests.run_invariants import main


class Launcher(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.scripts = self.root / "tests"
        self.scripts.mkdir()
        self.runs = self.root / "temp" / "invariant-runs"
        self.enterContext(patch.dict(os.environ))
        for name in ("UIKIT_SEG_READER", "UIKIT_WST_REQUIRE_LOCAL"):
            os.environ.pop(name, None)

    def invoke(self, expected, *flags):
        previous = set(self.runs.glob("*"))
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = main(flags, root=self.root)
        self.assertEqual(result, expected, out.getvalue()+err.getvalue())
        target, = set(self.runs.glob("*")).difference(previous)
        return target

    def test_modes_and_isolation(self):
        os.environ.update(UIKIT_MEDICAL_SAMPLE_ROOT="host", UIKIT_SPATIAL_DATA="assets",
                          UIKIT_ECG_REFERENCES="external", IX_CHART_KEYS="pie")
        (self.scripts / "test_invariant_source.py").write_text("""import os
from pathlib import Path
assert 'IX_CHART_KEYS' not in os.environ
assert os.environ['QT_QPA_PLATFORM'] == 'offscreen'
root = os.environ['UIKIT_MEDICAL_SAMPLE_ROOT']
if root == 'host':
    assert os.environ['UIKIT_ECG_REFERENCES'] == 'external'
    assert os.environ['UIKIT_SPATIAL_DATA'] == 'assets'
    print('使用宿主设置')
else:
    assert 'UIKIT_ECG_REFERENCES' not in os.environ
    assert os.environ['UIKIT_SPATIAL_DATA'] == root
    assert not list(Path(root).iterdir())
    print('空目录')
""", encoding="utf-8")
        (self.scripts / "test_more.py").write_text("print('[跳过] 需要窗口')", encoding="utf-8")
        first = self.invoke(0)
        saved = (first / "wall.log").read_bytes()
        self.assertIn("使用宿主设置", saved.decode("utf-8"))
        second = self.invoke(0, "--full", "--no-samples", "-j", "1")
        report = json.loads((second / "audit.json").read_bytes())
        self.assertEqual((report["total"], report["jobs"]), (2, 1))
        self.assertEqual(report["skipped"], {"tests/test_more.py": "需要窗口"})
        self.assertIn("空目录", (second / "wall.log").read_text(encoding="utf-8"))
        self.assertEqual(os.environ["UIKIT_MEDICAL_SAMPLE_ROOT"], "host")
        self.assertEqual(os.environ["IX_CHART_KEYS"], "pie")
        self.invoke(1, "--full", "--strict")
        self.assertEqual((first / "wall.log").read_bytes(), saved)

    def test_script_failure_and_missing_scope(self):
        self.invoke(2)
        (self.scripts / "test_invariant_fails.py").write_text("raise SystemExit(19)", encoding="utf-8")
        output = self.invoke(1)
        raw = json.loads((output / "summary.json").read_bytes())
        self.assertEqual(raw["results"][0]["returncode"], 19)
        self.assertEqual(json.loads((output / "audit.json").read_bytes())["wall_exit"], 1)
        os.environ["UIKIT_WST_REQUIRE_LOCAL"] = "1"
        self.invoke(2, "--no-samples")

    def test_disallow_optimized_children(self):
        os.environ["PYTHONOPTIMIZE"] = "1"
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as caught:
            main([], root=self.root)
        self.assertEqual(caught.exception.code, 2)
        self.assertFalse(self.runs.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
