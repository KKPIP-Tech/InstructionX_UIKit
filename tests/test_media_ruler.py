# -*- coding: utf-8 -*-
"""时间标尺的数值输入、鼠标回执、循环边界与播放同步。"""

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

from fractions import Fraction
from InstructionX_UIKit.media import MediaWindow
from InstructionX_UIKit.components import MediaTimeline, MediaTransport


class RulerTests(unittest.TestCase):
    def setUp(self):
        self.v = v = MediaTimeline()
        v.resize(824, 380)
        v.set_timebase(60, sample_rate=48000)
        v.set_bounds(0, 32)
        v.set_window(8, 24)
        v.set_position(960)
        v.set_loop((720, 1200))
        v.show()
        QTest.qWait(32)
        self.r = v.viewport()
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.close)

    def test_window_and_clock(self):
        v = self.v
        changes = []
        v.window_changed.connect(lambda *args: changes.append(args))
        for _ in range(100):
            v.zoom(2, 200, 800)
            self.assertEqual(v.time_window(), MediaWindow(10, 18))
            v.zoom(Fraction(1, 2), 200, 800)
        self.assertEqual(changes[-1], (MediaWindow(8, 24), 12, "zoom", 200))
        self.assertFalse(v.set_window(1, 4, revision=5))
        self.assertTrue(v.set_timebase(Fraction(30000, 1001), sample_rate=48000))
        v.set_bounds(-100, 1100)
        v.set_window(990, 1020)
        v.set_position(30000)
        v.display_unit("samples")
        self.assertEqual(v._format(v.presented_pts()), "48048000")
        v.display_unit("frames")
        self.assertEqual(v.position(), 30000)
        self.assertEqual(v.presented_pts(), 1001)
        v.set_window(-5, 5)
        v.display_unit("tc")
        self.assertTrue(v._format(-2).startswith("-"))
        v.set_timebase(24)
        self.assertFalse(v.display_unit("samples"))
        self.assertFalse(v.set_timebase(0))
        self.assertFalse(self.r.isEnabled())

    def test_mouse_seek_and_late(self):
        commands, previews = [], []
        self.v.seek_requested.connect(commands.append)
        self.v.scrubbed.connect(previews.append)
        r = self.r
        point = QPoint(round(r.x(12)), r.band()+32)
        QTest.mousePress(r, Qt.LeftButton, Qt.NoModifier, point)
        self.assertEqual(self.v.position(), 960)
        self.assertEqual(previews[-1], 720)
        self.assertEqual(commands, [])
        QTest.mouseRelease(r, Qt.LeftButton, Qt.NoModifier, point)
        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0].value, 720)
        a, b = self.v.request_seek(20), self.v.request_seek(90)
        self.assertTrue(self.v.set_position(90, request=b))
        self.assertFalse(self.v.set_position(20, request=a))
        self.assertEqual(self.v.position(), 90)
        self.assertEqual(len(commands), 3)
        self.v.locate_head()
        self.assertEqual(self.v.time_window().start, 0)

    def test_navigation_is_not_seek(self):
        r = self.r
        seeks = []
        self.v.seek_requested.connect(seeks.append)
        QTest.mousePress(r, Qt.LeftButton, Qt.NoModifier, QPoint(412, 34))
        QTest.mouseMove(r, QPoint(800, 34))
        QTest.mouseRelease(r, Qt.LeftButton, Qt.NoModifier, QPoint(800, 34))
        self.assertEqual(self.v.time_window(), MediaWindow(16, 32))
        self.assertEqual(seeks, [])
        QTest.mousePress(r, Qt.LeftButton, Qt.NoModifier, QPoint(212, r.band()+34))
        self.v.cancel_gesture()
        QTest.mouseRelease(r, Qt.LeftButton, Qt.NoModifier, QPoint(312, r.band()+34))
        self.assertEqual(seeks, [])
        self.v.set_bounds()
        live = []
        self.v.live_requested.connect(lambda: live.append(True))
        self.v._locate.click()
        self.assertEqual(live, [True])
        self.assertIsNone(self.v.request_seek(9))

    def test_drag_loop_and_playback(self):
        v, r = self.v, self.r
        loops = []
        v.loop_requested.connect(loops.append)
        p = QPoint(round(r.x(12)), r.band()+10)
        QTest.mousePress(r, Qt.LeftButton, Qt.NoModifier, p)
        QTest.mouseRelease(r, Qt.LeftButton, Qt.NoModifier, QPoint(round(r.x(14)), p.y()))
        self.assertEqual(loops[0].value, (840, 1200))
        self.assertEqual(v.loop_span(), (720, 1200))
        self.assertTrue(v.reject(loops[0], "保留原范围"))
        t = MediaTransport()
        t.set_state(length=1920, frame_rate=60, position=1199, playing=True,
                    loop_span=v.loop_span(), mode="section")
        a, b = v.loop_span()
        self.assertEqual(b-a, 480)
        frame = a+(t.position()+1-a) % (b-a)
        t.set_position(frame)
        v.set_position(frame)
        self.assertEqual((t.position(), v.position()), (720, 720))
        self.assertIsNone(v.request_loop((1, 1)))
        v._clear.click()
        self.assertTrue(v.set_loop(None, request=loops[-1]))
        self.assertIsNone(v.loop_span())
        t.deleteLater()

    def test_numeric_and_backend(self):
        v = self.v
        issued = []
        v.seek_requested.connect(issued.append)
        v._fields[2].setText("894")
        QTest.keyClick(v._fields[2], Qt.Key_Return)
        self.assertEqual(issued[-1].value, 894)
        stats = self.r.render_stats()
        self.assertGreater(stats["draws"], 0)
        self.assertEqual(stats["backend"], "raster" if APP.platformName() in ("offscreen", "minimal") else "canvas")


if __name__ == "__main__":
    unittest.main(verbosity=2)
