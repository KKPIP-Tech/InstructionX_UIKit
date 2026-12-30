# -*- coding: utf-8 -*-
"""在独立 Qt 进程验证窗口退出码、异步中止、清理和下一场景的边界。"""

from contextlib import redirect_stderr
import io
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget

from tests.perf.event_scenario import run_event_scenario

APP = QApplication.instance() or QApplication([])


class EventSteps(unittest.TestCase):
    def run_scenario(self, scenario, expected, *, diagnostic=""):
        quit_before = APP.quitOnLastWindowClosed()
        hook = sys.excepthook
        errors = io.StringIO()
        with redirect_stderr(errors):
            status = run_event_scenario(APP, scenario)
        self.assertEqual(status, expected, errors.getvalue())
        self.assertEqual(APP.quitOnLastWindowClosed(), quit_before)
        self.assertIs(sys.excepthook, hook)
        if diagnostic:
            self.assertIn(diagnostic, errors.getvalue())
        elif not expected:
            self.assertFalse(errors.getvalue(), errors.getvalue())

    def test_close_last_and_continue(self):
        self.addCleanup(APP.setQuitOnLastWindowClosed, APP.quitOnLastWindowClosed())
        APP.setQuitOnLastWindowClosed(True)
        trace = []

        def close():
            widget = QWidget()
            widget.show()
            yield 0
            widget.close()
            widget.deleteLater()
            yield 10
            trace.append("关闭后")

        self.run_scenario(close(), 0)
        self.assertEqual(trace, ["关闭后"])

    def test_explicit_exit_and_result(self):
        def explicit():
            yield 0
            APP.exit(9)

        def returned():
            yield 0
            return 7

        self.run_scenario(explicit(), 9)
        self.run_scenario(returned(), 7)

    def test_abort_never_crosses_to_next_scenario(self):
        for status in (0, 8):
            with self.subTest(status=status):
                trace = []

                def first():
                    try:
                        APP.exit(status)
                        yield 0
                        trace.append("旧步骤")
                    finally:
                        trace.append("已清理")

                def second():
                    yield 10
                    trace.append("新步骤")

                self.run_scenario(first(), status or 1, diagnostic="" if status else "场景结束前")
                self.assertEqual(trace, ["已清理"])
                self.run_scenario(second(), 0)
                self.assertEqual(trace, ["已清理", "新步骤"])

    def test_exceptions(self):
        def fail():
            raise AssertionError("回调反例")

        def step():
            yield 0
            fail()

        def callback():
            QTimer.singleShot(0, APP, fail)
            yield 100

        for which in (step, callback):
            with self.subTest(where=which.__name__):
                self.run_scenario(which(), 1, diagnostic="回调反例")


if __name__ == "__main__":
    unittest.main(verbosity=2)
