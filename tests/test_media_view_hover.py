# -*- coding: utf-8 -*-
"""视频画面失效时撤下宿主临时取样，确认取点与悬停生命周期独立。"""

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

from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit.components import VideoViewer
from _media_wait import until


class Pointer(unittest.TestCase):
    def setUp(self):
        w = self.w = VideoViewer(controls=False)
        self.v = w.viewport()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(640, 480)
        img = self.img = QImage(320, 180, QImage.Format_RGBA8888)
        img.fill(Qt.blue)
        w.set_frame(img, source_id="coast", frame_id=41)
        w.show()
        until(lambda: w.displayed_frame)
        self.events, self.clicks = [], []
        w.pointer_moved.connect(self.events.append)
        w.pointer_clicked.connect(self.clicks.append)

    def move(self, x, y=240):
        p = QPointF(x, y)
        APP.sendEvent(self.v, QMouseEvent(QEvent.MouseMove, p, self.v.mapToGlobal(p),
                                        Qt.NoButton, Qt.NoButton, Qt.NoModifier))

    def start(self):
        self.events.clear()
        for x in range(32, 321):
            self.move(x)
        until(lambda: bool(self.events))
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0].pixel, (160, 90))
        self.assertTrue(self.events[0].inside)

    def check_end(self):
        self.assertIsNone(self.w._hit)
        self.assertEqual(len(self.events), 2)
        self.assertIsNone(self.events[1])
        APP.sendEvent(self.v, QEvent(QEvent.Leave))
        self.assertEqual(len(self.events), 2)

    def test_black_bar_and_leave(self):
        self.start()
        self.move(20, 8)
        until(lambda: len(self.events) > 1)
        self.check_end()
        self.assertFalse(self.clicks)

    def test_seek_clears_immediately(self):
        self.start()
        self.move(400)
        self.w.set_state("seeking")
        self.assertFalse(self.v._move.isActive())
        self.check_end()
        self.w.set_state("ready")
        self.assertFalse(self.clicks)

    def test_tool_switch_and_view_change(self):
        self.start()
        self.w.set_tool("mask")
        self.check_end()
        self.w.set_tool("pick")
        self.start()
        self.w.set_view(zoom=1.5)
        self.check_end()

    def test_window_deactivation(self):
        self.start()
        APP.sendEvent(self.v, QEvent(QEvent.WindowDeactivate))
        self.check_end()
        self.assertFalse(self.clicks)

    def test_hide_and_return(self):
        self.start()
        self.w.on_ui_deactivated()
        self.check_end()
        self.w.on_ui_activated()
        APP.processEvents()
        self.assertFalse(self.clicks)

    def test_draw_new_frame_clears_once(self):
        self.start()
        self.w.set_frame(self.img, frame_id=42, source_id="coast")
        until(lambda: self.w.displayed_frame and self.w.displayed_frame.frame_id == 42)
        self.check_end()
        self.w.set_frame(self.img, frame_id=43, source_id="coast")
        until(lambda: self.w.displayed_frame and self.w.displayed_frame.frame_id == 43)
        self.assertEqual(len(self.events), 2)

    def test_reentrant_end_when_host_clears(self):
        self.start()
        def receive(hit):
            if hit is None:
                self.w.clear()
        self.w.pointer_moved.connect(receive)
        APP.sendEvent(self.v, QEvent(QEvent.Leave))
        self.check_end()
        self.assertIsNone(self.w.displayed_frame)

    def test_reentrant_frame_change_cannot_announce_stale_frame(self):
        self.start()
        drawn = []
        self.w.frame_drawn.connect(lambda frame: drawn.append(frame.frame_id))
        self.w.pointer_moved.connect(lambda hit: self.w.clear() if hit is None else None)
        self.w.set_frame(self.img, source_id="coast", frame_id=42)
        until(lambda: self.w.displayed_frame is None)
        self.assertNotIn(42, drawn)
        self.check_end()

    def test_no_fake_hover_on_single_click(self):
        QTest.mouseClick(self.v, Qt.LeftButton, pos=QPoint(120, 110))
        APP.sendEvent(self.v, QEvent(QEvent.Leave))
        self.assertEqual(len(self.clicks), 1)
        self.assertFalse(self.events)

    def test_confirmed_point_survives_transient_hover(self):
        QTest.mouseClick(self.v, Qt.LeftButton, pos=QPoint(120, 110))
        self.assertEqual(len(self.clicks), 1)
        self.start()
        APP.sendEvent(self.v, QEvent(QEvent.Leave))
        self.check_end()
        self.assertEqual(self.w._confirmed, self.clicks[0])
        self.assertEqual(len(self.clicks), 1)

if __name__ == "__main__":
    unittest.main(verbosity=2)
