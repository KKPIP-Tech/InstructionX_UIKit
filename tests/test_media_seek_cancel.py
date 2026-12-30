# -*- coding: utf-8 -*-
"""控制条拖动中断、释放以及录入新素材时的时钟和回执边界。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


from PySide6.QtGui import QTouchEvent
from InstructionX_UIKit.components import MediaTransport


class Scrub(unittest.TestCase):
    def setUp(self):
        self.t = t = MediaTransport()
        self.s = t._seek
        t.set_state(length=900, frame_rate=30, position=100, epoch=5, playing=True)
        self.previews, self.requests, self.cancelled = [], [], []
        t.scrub_cancelled.connect(lambda: self.cancelled.append(t.position()))
        t.scrubbed.connect(self.previews.append)
        t.command_requested.connect(self.requests.append)
        self.addCleanup(self.dispose)
        t.setAttribute(Qt.WA_ShowWithoutActivating)
        t.resize(795, 315)
        t.show()
        QTest.qWait(45)

    def dispose(self):
        self.t.close()
        self.t.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def start(self):
        s = self.s
        QTest.mousePress(s, Qt.LeftButton, Qt.NoModifier, s.rect().center())
        self.assertGreater(self.previews[-1], 350)
        self.assertTrue(s.isSliderDown())
        self.assertEqual((self.t.position(), self.t.is_playing()), (100, True))
        self.t.set_position(134, epoch=5)
        self.assertNotEqual(s.sliderPosition(), 134)
        self.assertFalse(self.requests)

    def check_reset(self, frame=134):
        t, s = self.t, self.s
        self.assertFalse(s.isSliderDown())
        self.assertEqual((s.sliderPosition(), s.value(), t.position()), (frame, frame, frame))
        calls = len(self.previews)
        QTest.mouseRelease(s, Qt.LeftButton, Qt.NoModifier, QPoint(s.width()-1, 10))
        self.assertFalse(self.requests)
        self.assertEqual(len(self.previews), calls)
        self.assertIsNone(s._touch_anchor)
        self.assertEqual(self.cancelled, [frame])

    def test_deactivate(self):
        self.start()
        self.t.on_ui_deactivated()
        self.t.on_ui_activated()
        self.check_reset()

    def test_hidden(self):
        self.start()
        self.t.hide()
        self.t.show()
        self.check_reset()

    def test_disabled_then_reenabled(self):
        self.start()
        self.t.set_capabilities({"play"})
        self.t.set_capabilities({"play", "seek"})
        self.check_reset()

    def test_disabling_the_widget_keeps_state(self):
        self.start()
        self.t.setEnabled(False)
        self.t.setEnabled(True)
        self.check_reset()

    def test_hide_during_scrub_callback(self):
        t, s = self.t, self.s
        t.scrubbed.connect(t.hide)
        QTest.mousePress(s, Qt.LeftButton, Qt.NoModifier, s.rect().center())
        self.assertFalse(t.isVisible())
        t.show()
        self.check_reset(100)

    def test_mouse_lost(self):
        self.start()
        APP.sendEvent(self.s, QEvent(QEvent.UngrabMouse))
        self.check_reset()

    def test_new_clock_clears_touch_capture(self):
        s = self.s
        s._finger = 23
        s._touch_anchor = (6, 103)
        s.setSliderDown(True)
        s.setSliderPosition(560)
        self.t.set_state(length=210, frame_rate=30, position=48, epoch=6)
        self.assertIsNone(s._finger)
        self.check_reset(48)

    def test_explicit_cancel_is_idempotent(self):
        self.start()
        self.assertTrue(self.t.cancel_scrub())
        self.assertFalse(self.t.cancel_scrub())
        self.check_reset()
        self.assertTrue(self.t.is_playing())

    def test_touch_cancel(self):
        self.start()
        self.s._finger = 12
        APP.sendEvent(self.s, QTouchEvent(QEvent.TouchCancel))
        self.assertIsNone(self.s._finger)
        self.check_reset()

    def test_return_to_old_position_while_clock_advanced(self):
        self.start()
        self.s.setSliderPosition(100)
        self.s.setSliderDown(False)
        command, = self.requests
        self.assertEqual((command.kind, command.value), ("seek", 100))
        self.assertEqual(self.t.position(), 134)
        self.assertFalse(self.cancelled)

    def test_inline_clock_is_a_preview_until_release(self):
        t = MediaTransport(inline=True)
        self.addCleanup(t.close)
        t.setAttribute(Qt.WA_ShowWithoutActivating)
        t.resize(650, 40)
        t.set_state(length=700, frame_rate=30, position=120)
        t.show()
        QTest.qWait(35)
        s = t._seek
        s.setSliderDown(True)
        s.setSliderPosition(390)
        self.assertEqual(t._time.text(), "00:00:13:00")
        t.set_position(180)
        self.assertEqual(t._time.text(), "00:00:13:00")
        self.assertEqual(t.position(), 180)
        t.cancel_scrub()
        self.assertEqual(t._time.text(), "00:00:06:00")
        self.assertEqual(s.value(), 180)

    def test_ordinary_release_once(self):
        self.start()
        QTest.mouseRelease(self.s, Qt.LeftButton, Qt.NoModifier, QPoint(self.s.width()-1, 10))
        cmd, = self.requests
        self.assertEqual((cmd.kind, cmd.value), ("seek", 899))
        self.assertEqual(self.t.position(), 134)
        self.assertTrue(self.t.acknowledge(cmd, frame=898, playing=False))
        self.assertEqual(self.s.value(), 898)
        self.assertFalse(self.cancelled)


if __name__ == "__main__":
    unittest.main(verbosity=2)
