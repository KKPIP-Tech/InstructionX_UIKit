# -*- coding: utf-8 -*-
"""用隔离子进程验证测试墙报告能区分执行失败、用例跳过、预期失败和证据残缺。"""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from tempfile import TemporaryDirectory
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


from tests.wall_report import audit, main, read_text
from tools.run_test_wall import main as run_wall


class EvidenceContracts(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.summary, self.log = self.root / "result.json", self.root / "result.log"

    def execute(self, scripts, exit_code):
        tests = self.root / "tests"
        tests.mkdir()
        for name, body in scripts.items():
            (tests / f"test_{name}.py").write_text(body, encoding="utf-8")
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = run_wall(["--root", str(self.root), "--json", "--jobs", "2"])
        self.assertEqual(code, exit_code, err.getvalue())
        # 同时覆盖 Windows PowerShell 重定向和 UTF-8 管道。
        self.summary.write_text(out.getvalue(), encoding="utf-8-sig")
        self.log.write_text(err.getvalue(), encoding="utf-16")
        return json.loads(read_text(self.summary)), read_text(self.log)

    def report(self, *options):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(self.summary), str(self.log), "--json", *options])
        return code, json.loads(out.getvalue()) if code != 2 else err.getvalue()

    def test_subcases_themes_and_skips(self):
        self.execute({
            "nothing": "",
            "requires_window": "print('[跳过] 桌面')",
            "partial": "print('[通过] 常规')\nprint('[跳过] 扩展')",
            "visual_compat": "import sys\nprint(sys.argv[-1])",
            "mixed": """import unittest
class Sample(unittest.TestCase):
    @unittest.skip("缺少条件")
    def test_a(self): pass
    @unittest.expectedFailure
    def test_b(self): self.fail("已知")
    def test_c(self): pass
unittest.main()
""",
        }, 0)
        code, report = self.report()
        self.assertEqual(code, 0)
        self.assertEqual(report["total"], 6)
        self.assertEqual(report["unittest"], {"ran": 3, "skipped": 1, "expected failures": 1})
        self.assertEqual(report["skipped"], {"tests/test_requires_window.py": "桌面"})
        self.assertEqual(report["notices"], {
            "tests/test_mixed.py": {"skipped": 1, "expected failures": 1},
            "tests/test_partial.py": {"partial": ["扩展"]},
        })
        self.assertEqual(self.report("--strict")[0], 1)

    def test_failed_script_and_silent_exceptions(self):
        self.execute({
            "failure": "raise SystemExit(9)",
            "worker": """from threading import Thread
def broken(): raise AssertionError("后台失败")
worker = Thread(target=broken)
worker.start()
worker.join(5)
""",
            "zero": "import unittest\nunittest.main(exit=False)",
            "misreported": """import unittest
class Sample(unittest.TestCase):
    def test_one(self): self.fail("未传递退出码")
unittest.main(exit=False)
""",
        }, 1)
        code, report = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(report["failed"], ["tests/test_failure.py"])
        self.assertEqual(set(report["issues"]), {
            "tests/test_zero.py", "tests/test_worker.py", "tests/test_misreported.py",
        })

    def test_mixed_or_truncated_evidence_is_rejected(self):
        payload, log = self.execute({"ok": "print('完成')"}, 0)
        self.assertEqual(self.report("--strict")[0], 0)
        for broken in (log.replace("exit=0", "exit=9"), log + log, log.split("END tests/")[0]):
            with self.assertRaises(ValueError):
                audit(payload, broken)
        timed = log.replace("END tests/", "TIMEOUT tests/test_ok.py after 1s\nEND tests/").replace("exit=0", "exit=124")
        row = dict(payload["results"][0], returncode=124, timed_out=True)
        result = dict(payload, passed=0, failed=1, results=[row])
        self.assertEqual(audit(result, timed)["failed"], ["tests/test_ok.py"])
        with self.assertRaises(ValueError):
            audit(result, log.replace("exit=0", "exit=124"))
        with self.assertRaises(ValueError):
            audit(dict(payload, passed=0), log)
        self.summary.write_text("{", encoding="utf-8")
        self.assertEqual(self.report()[0], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
