# -*- coding: utf-8 -*-
"""首次由 Lean 搜索提出的场景。日常回放无需 Lean，严格模式直接断言使用契约。"""

import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.discovery import callbacks

STRICT = __name__ == "__main__" and "--strict" in sys.argv


def outstanding(test):
    # 采样和已知形态验证均在 setUp。这里只包住最后一条契约断言。
    return test if STRICT else unittest.expectedFailure(test)


class Controls(unittest.TestCase):
    def test_single_binding_and_shutdown(self):
        for events in (["refresh"], ["AA", "cancel", "refresh"], ["BA", "refresh"],
                       ["BB", "refresh"], ["toggleA", "refresh", "toggleA"]):
            with self.subTest(events=events):
                result = callbacks.observe(events)
                self.assertFalse(any(map(callbacks.violates, result["states"])))
                enabled = result["states"][-1][1]
                self.assertEqual(result["before"], dict(calls=["B"] if enabled else [], ambiguous=0))
                self.assertEqual(result["closed"][2:6], [0, 0, 0, 0])
                self.assertEqual(result["after"], dict(calls=[], ambiguous=0))

    def test_invalid_action_is_not_a_no_op(self):
        with self.assertRaisesRegex(ValueError, "无法回放"):
            callbacks.observe(["refresh", "unknown"])


class Reentrant(unittest.TestCase):
    def setUp(self):
        other = self._testMethodName == "test_disabled_during_install"
        listener = "AB" if other else "AA"
        result = callbacks.observe([listener, "refresh"])
        initial, armed, final = result["states"]
        self.assertEqual(initial, [1, 1, 1, 1, 1, 1, 0])
        self.assertEqual(armed, initial[:6] + [2 if other else 1])
        self.assertEqual(final[:2], [1, 0] if other else [0, 1])
        self.assertEqual(final[6], 0)
        self.assertEqual(result["closed"][:4], final[:2] + [0, 0])
        self.assertEqual(result["closed"][6], 0)
        self.values = {
            "test_unique_binding": (final[2:6], [0, 1, 0, 2], [0, 1, 0, 1]),
            "test_keyboard": (result["before"], dict(calls=[], ambiguous=1),
                              dict(calls=["B"], ambiguous=0)),
            "test_shutdown": ((result["closed"][4:6], result["after"]),
                              ([0, 1], dict(calls=["B"], ambiguous=0)),
                              ([0, 0], dict(calls=[], ambiguous=0))),
            "test_disabled_during_install": (final[2:6], [1, 1, 1, 1], [1, 0, 1, 0]),
        }
        if other:
            self.assertEqual(result["before"], dict(calls=[], ambiguous=0))
            self.assertEqual(result["closed"][4:6], [0, 0])
            self.assertEqual(result["after"], dict(calls=[], ambiguous=0))
        self.actual, observed, self.expected = self.values[self._testMethodName]
        self.assertIn(self.actual, (observed, self.expected), "实测已发生变化，请复查")

    @outstanding
    def test_unique_binding(self):
        self.assertEqual(self.actual, self.expected, "独立键只能有一份有效绑定")

    @outstanding
    def test_keyboard(self):
        self.assertEqual(self.actual, self.expected, "按一次 Ctrl+M 应当执行一次 B")

    @outstanding
    def test_shutdown(self):
        self.assertEqual(self.actual, self.expected, "关闭后应解除绑定且不能执行 B")

    @outstanding
    def test_disabled_during_install(self):
        self.assertEqual(self.actual, self.expected, "通知中已停用的 B 无需再绑定")


if __name__ == "__main__":
    unittest.main(argv=[v for v in sys.argv if v != "--strict"], verbosity=2)
