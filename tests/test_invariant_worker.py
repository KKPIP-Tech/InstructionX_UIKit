# -*- coding: utf-8 -*-
"""验证后台测试不会把失败、卡住或异常返回值记为成功。"""

from pathlib import Path
import subprocess
import sys
from threading import Event, get_ident
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests._worker import in_worker


class WorkerBoundary(unittest.TestCase):
    def test_result_and_error(self):
        self.assertNotEqual(get_ident(), in_worker(get_ident))
        token = object()
        self.assertIs(in_worker(lambda x: x, token), token)
        self.assertIs(in_worker(lambda: False), False)
        error = TimeoutError("生产者报告超时")

        def fail():
            raise error

        with self.assertRaises(TimeoutError) as caught:
            in_worker(fail)
        self.assertIs(caught.exception, error)

    def test_deadline(self):
        release, exited = Event(), Event()

        def blocked():
            try:
                release.wait(5)
            finally:
                exited.set()

        try:
            with self.assertRaisesRegex(AssertionError, "blocked"):
                in_worker(blocked, timeout=.05)
        finally:
            release.set()
            self.assertTrue(exited.wait(5))
        called = []
        for timeout in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                in_worker(called.append, 1, timeout=timeout)
        self.assertFalse(called)

    def test_script_status(self):
        # 真实的脚本退出码也必须失败。只检查日志会漏掉 CI 误判。
        program = """
from tests._worker import in_worker
def produce():
    raise AssertionError('worker-regression')
in_worker(produce)
"""
        result = subprocess.run([sys.executable, "-c", program], cwd=ROOT, timeout=20,
                                capture_output=True, encoding="utf-8", errors="replace")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AssertionError: worker-regression", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
