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


from tests.wall_report import audit, inspect_outputs, main, read_text
from tools.run_test_wall import main as run_wall


VISUAL = """import json, sys
_, mode, _, index, count = sys.argv[1:]
keys = list("abcdefg")
items = [{"mode": mode, "page": p} for p in keys[int(index)-1::int(count)]]
print("[逐页对照] " + json.dumps(dict(catalog=keys, pages=items, settle_ms=300)))
"""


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
            "visual_compat": VISUAL,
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
        self.assertEqual(report["total"], 10)
        self.assertEqual(report["unittest"], {"ran": 3, "skipped": 1, "expected failures": 1})
        self.assertEqual(report["skipped"], {"tests/test_requires_window.py": "桌面"})
        self.assertEqual(report["notices"], {
            "tests/test_mixed.py": {"skipped": 1, "expected failures": 1},
            "tests/test_partial.py": {"partial": ["扩展"]},
            "tests/test_nothing.py": {"silent": True},
        })
        self.assertEqual(self.report("--strict")[0], 1)

    def test_partial_or_repeated_pages(self):
        payload, log = self.execute({"visual_compat": VISUAL}, 0)
        self.assertEqual(audit(payload, log)["visual_pages"], dict.fromkeys(("light", "dark"), list("abcdefg")))
        for old, new in (('[逐页对照]', '[其他]'), ('"page": "a"', '"page": "d"'),
                         ('"mode": "light"', '"mode": "dark"'), ('"settle_ms": 300', '"settle_ms": 0'),
                         ('"catalog": ["a"', '"catalog": ["x"'), ('"page": "g"', '"page": "z"')):
            with self.subTest(old=old, new=new):
                altered = log.replace(old, new, 1)
                self.assertNotEqual(altered, log)
                with self.assertRaisesRegex(ValueError, "逐页对照"):
                    audit(payload, altered)

    def test_assertions_enabled(self):
        # 现有自测含独立 assert。使用 -O 或 PYTHONOPTIMIZE 会令其消失。
        self.assertTrue(__debug__, "必须启用 Python 断言，请移除 -O 和 PYTHONOPTIMIZE")

    def test_scope_and_schedule(self):
        payload, log = self.execute({"visual_compat": VISUAL, "data": "print('已跑')"}, 0)
        options = ("--root", str(self.root), "--expect-pattern")
        self.assertEqual(self.report(*options, "test_*.py", "--strict")[0], 0)
        self.assertEqual(self.report(*options, "test_data.py")[0], 2)
        self.assertEqual(self.report(*options, "test_unknown.py")[0], 2)
        (self.root / "tests/test_new.py").touch()
        self.assertEqual(self.report(*options, "test_*.py")[0], 2)
        for separator in ("\n", "\r\n"):
            text = separator.join(log.splitlines())
            with self.subTest(separator=repr(separator)):
                self.assertEqual(audit(payload, text)["total"], 7)
                for broken in (text.replace("共 7 项", "共 6 项"), text.replace("[调度]", "[其他]")):
                    with self.assertRaisesRegex(ValueError, "调度清单"):
                        audit(payload, broken)
        for changed in ({"jobs": 0}, {"failed": False}, {"total": 7.0}, {"elapsed_seconds": -1},
                        {"elapsed_seconds": float("inf")}, {"elapsed_seconds": True}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                audit(dict(payload, **changed), log)
        for item in ({"duration_seconds": float("nan")}, {"returncode": False}, {"timed_out": 0}):
            row = dict(payload["results"][0], **item)
            with self.subTest(item=item), self.assertRaises(ValueError):
                audit(dict(payload, results=[row, *payload["results"][1:]]), log)

    def test_exclusive_evidence(self):
        payload, log = self.execute({"a": "print('甲')", "b": "print('乙')"}, 0)
        for wrong in ("test_a.py", [None], ["missing.py"], ["test_a.py", "test_a.py"]):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "独占"):
                audit(dict(payload, exclusive=wrong), log)
        for key in ("a", "b"):
            with self.assertRaisesRegex(ValueError, "独占任务"):
                audit(dict(payload, exclusive=[f"test_{key}.py"]), log)
        with self.assertRaisesRegex(ValueError, "并发上限"):
            audit(dict(payload, jobs=1), log.replace("2 路并行", "1 路并行"))

    def test_window_process_output(self):
        row = dict(returncode=0, skip_reason=None)
        messages = {"empty": "", "skipped": "Ran 2 tests in 0.1s\n\nOK (skipped=1)",
                    "crashed": "Windows fatal exception: access violation",
                    "worker": "Exception in thread producer:", "good": "[通过] 实窗"}
        rows = dict.fromkeys(messages, row)
        report = inspect_outputs(rows, messages)
        self.assertEqual(set(report["issues"]), {"crashed", "worker"})
        self.assertEqual(report["notices"], {"empty": {"silent": True}, "skipped": {"skipped": 1}})
        for missing in ({}, {"unknown": ""}, {"good": "完成"}):
            with self.assertRaises(ValueError):
                inspect_outputs(rows, missing)

    def test_unverified_and_silent(self):
        self.execute({"silent": "", "mixed": "print('[通过] 小图')\nprint('[未验证] 大图')"}, 0)
        code, report = self.report()
        self.assertEqual(code, 0)
        self.assertEqual(report["notices"], {"tests/test_silent.py": {"silent": True},
                                             "tests/test_mixed.py": {"unverified": ["大图"]}})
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

    def test_multiple_subtests_and_damaged_output(self):
        payload, log = self.execute({"skips": """import unittest
class Check(unittest.TestCase):
    def test_subcases(self):
        for key in ("甲", "乙"):
            with self.subTest(key=key):
                self.skipTest("示例")
unittest.main()
"""}, 0)
        report = audit(payload, log)
        self.assertFalse(report["issues"])
        self.assertEqual(report["unittest"], {"ran": 1, "skipped": 2})
        self.assertEqual(self.report("--strict")[0], 1)
        for damaged in (log.replace("Ran 1 test", "截断"), log.replace("OK (skipped=2)", "FAILED"),
                        log.replace("skipped=2", "skipped=?"), log.replace("skipped=2", "skipped=1, skipped=1")):
            self.assertIn("tests/test_skips.py", audit(payload, damaged)["issues"])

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
