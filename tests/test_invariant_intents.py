# -*- coding: utf-8 -*-
"""仪表仅发出编辑意图，有效值须由当前宿主的匹配回执确认。"""

from itertools import permutations
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import ComTuner, DataMap, FrameMeta
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)
INITIAL = dict(radio="A", active="03", standby="01", spacing=25, activity="空闲")
SWAPPED = dict(INITIAL, active="02", standby="03")


def packet(sequence, values, *, source="测试", session="甲"):
    return DataMap(values, meta=FrameMeta(source=source, session=session, sequence=sequence))


class IntentContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.view = view = ComTuner()
        self.addCleanup(dispose, view)
        view.set_config(channel_plan=["01", "02", "03"])
        self.events = []
        view.swap_requested.connect(self.record)

    def record(self, radio, channel):
        self.events.append((radio, channel, self.view.request_id(), self.view.edit_state()))

    def begin(self, sequence):
        view = self.view
        view.set_data(packet(sequence, INITIAL))
        self.events.clear()
        QTest.keyClick(view, Qt.Key_Right)
        self.assertEqual((view.edit_state(), view.draft()), ("editing", "02"))
        QTest.keyClick(view, Qt.Key_Return)
        request = view.request_id()
        self.assertTrue(request)
        self.assertEqual(self.events, [("A", "02", request, "pending")])
        return request

    def test_terminal_reply_wins(self):
        """回执、拒绝、前一请求和取消按键交错，只接受第一个有效终态。"""
        view = self.view
        serial = 0
        old = "未知"
        for reason in ("rejected", "timeout", "conflict"):
            for order in permutations(("accepted", "applied", reason, "old", "cancel")):
                with self.subTest(reason=reason, order=order):
                    serial += 2
                    request = self.begin(serial)
                    self.assertNotEqual(request, old)
                    state = "pending"
                    for event in order:
                        pending = state in ("pending", "accepted")
                        if event == "old":
                            self.assertFalse(view.resolve_request(old, "applied", packet(serial + 1, SWAPPED)))
                        elif event == "cancel":
                            QTest.keyClick(view, Qt.Key_Escape)
                            view.submit()
                        else:
                            payload = packet(serial + 1, SWAPPED) if event == "applied" else None
                            self.assertEqual(view.resolve_request(request, event, payload), pending)
                            if pending:
                                state = event
                        self.assertEqual(dict(view.data()), SWAPPED if state == "applied" else INITIAL)
                        self.assertEqual(view.edit_state(), state)
                        self.assertEqual(view.request_id(), request if state in ("pending", "accepted") else None)
                        self.assertEqual(len(self.events), 1)
                    old = request

    def test_invalid_packet_retry_and_session_change(self):
        view = self.view
        request = self.begin(10)
        for wrong in (packet(9, SWAPPED), packet(11, SWAPPED, source="其他"),
                      packet(11, SWAPPED, session="乙"), packet(11, dict(SWAPPED, radio="B")),
                      packet(11, INITIAL)):
            self.assertFalse(view.resolve_request(request, "applied", wrong))
            self.assertEqual(view.request_id(), request)
            self.assertEqual(dict(view.data()), INITIAL)
        self.assertTrue(view.resolve_request(request, "applied", packet(11, SWAPPED)))
        request = self.begin(12)
        # 未经宿主激活的新会话不生效，正式切换后旧回执才应失效。
        view.set_data(packet(1, INITIAL, session="乙"))
        self.assertEqual(view.request_id(), request)
        self.assertEqual(view.data().meta.session, "甲")
        view.activate_session("测试", "乙")
        view.set_data(packet(1, INITIAL, session="乙"))
        self.assertEqual(view.data().meta.session, "乙")
        self.assertFalse(view.resolve_request(request, "applied", packet(13, SWAPPED)))
        self.assertEqual(view.edit_state(), "conflict")
        self.assertIsNone(view.request_id())
        self.assertEqual(dict(view.data()), INITIAL)

    def test_synchronous_resolution_inside_signal(self):
        view = self.view
        view.set_data(packet(1, INITIAL))
        results = []

        def respond(*_):
            results.append(view.resolve_request(view.request_id(), "applied", packet(2, SWAPPED)))

        view.swap_requested.connect(respond)
        QTest.keyClick(view, Qt.Key_Right)
        QTest.keyClick(view, Qt.Key_Return)
        self.assertEqual(results, [True])
        self.assertEqual(len(self.events), 1)
        self.assertEqual(view.edit_state(), "applied")
        self.assertIsNone(view.request_id())
        self.assertEqual(dict(view.data()), SWAPPED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
