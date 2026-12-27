# -*- coding: utf-8 -*-
"""项目时基、播放条控制域和真实拖动回归。"""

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
from InstructionX_UIKit.media import FrameClock, MediaWindow, TimeSegment
from InstructionX_UIKit.components import MediaTransport


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.view = t = MediaTransport()
        t.resize(824, 306)
        t.set_state(length=1920, frame_rate=60, position=756, loop_span=(120, 180))
        t.show()
        APP.processEvents()
        self.addCleanup(t.deleteLater)
        self.addCleanup(t.close)

    def test_anchor_and_projection(self):
        window = w = MediaWindow(8, 24)
        self.assertEqual(w.at(200, 800), 12)
        for i in range(100):
            w = w.zoom(2, 200, 800)
            self.assertEqual(w, MediaWindow(10, 18))
            w = w.zoom(Fraction(1, 2), 200, 800)
        self.assertEqual(w, window)
        self.assertEqual(w.x(12, 800), 200)
        r = FrameClock(Fraction(30000, 1001))
        self.assertEqual(r.at(30000), 1001)
        self.assertEqual(r.at(30000)*48000, 48048000)
        self.assertEqual(r.frame_at(r.at(-1234567890)), -1234567890)
        reverse = TimeSegment(w, 30, -2)
        self.assertEqual(reverse.source_at(12), 22)
        self.assertEqual(reverse.project_at(22), 12)
        self.assertIsNone(reverse.source_at(24))
        self.assertEqual(TimeSegment(w, 14, 0).project_at(14), w)
        self.assertEqual(FrameClock(60, (0, 0.02, 0.051)).frame_at(0.05), 1)

    def test_timecode_and_last_frame(self):
        t = self.view
        self.assertEqual(t._time.text(), "00:00:12:36")
        self.assertEqual(t._duration.text(), "00:00:32:00")
        self.assertAlmostEqual(49+702*t._seek.value()/t._seek.maximum(), 325.2, delta=0.5)
        slider = t._seek
        seeks, previews = [], []
        t.seek_requested.connect(seeks.append)
        t.scrubbed.connect(previews.append)
        QTest.mousePress(slider, Qt.LeftButton, Qt.NoModifier, QPoint(36, 12))
        QTest.mouseMove(slider, QPoint(slider.width()-1, 12))
        self.assertEqual(len(seeks), 0)
        self.assertEqual(previews[-1], 1919)
        self.assertEqual(t.position(), 756)
        QTest.mouseRelease(slider, Qt.LeftButton, Qt.NoModifier, QPoint(slider.width()-1, 12))
        self.assertEqual(len(seeks), 1)
        self.assertEqual(seeks[0].value, 1919)
        self.assertTrue(t.acknowledge(seeks[0], frame=1919))
        self.assertFalse(t._icons["next"].isEnabled())
        self.assertIsNone(t.request("step", 1))
        self.assertFalse(t.set_position(1920))

    def test_delayed_ack(self):
        t = self.view
        cmds = []
        t.command_requested.connect(cmds.append)
        t._icons["play"].click()
        t._icons["play"].click()
        self.assertEqual([c.kind for c in cmds], ["play", "pause"])
        self.assertTrue(t.acknowledge(cmds[1], playing=False, frame=760))
        self.assertFalse(t.acknowledge(cmds[0], playing=True, frame=757))
        self.assertFalse(t.is_playing())
        self.assertEqual(t.position(), 760)
        one, two = t.request("seek", 20), t.request("seek", 90)
        self.assertTrue(t.acknowledge(two, frame=90, pts=Fraction(3, 2)))
        self.assertFalse(t.acknowledge(one, frame=20))
        self.assertEqual(t.position(), 90)
        self.assertEqual(len(cmds), 4)

    def test_epoch_and_live(self):
        t = self.view
        cmd = t.request("seek", 70)
        self.assertTrue(t.set_state(frame_rate=60, length=None, live=True, epoch=9))
        self.assertFalse(t.acknowledge(cmd, frame=70))
        self.assertFalse(t.set_position(30, epoch=8))
        self.assertFalse(t._seek.isEnabled())
        self.assertIsNone(t.request("seek", 120))
        self.assertTrue(t.set_position(3900, epoch=9))
        self.assertFalse(t.set_state(frame_rate=60, length=100, epoch=8))
        self.assertEqual(t.position(), 3900)
        self.assertTrue(t.set_state(frame_rate=60, length=0))
        self.assertFalse(t._icons["play"].isEnabled())

    def test_loop_and_keyboard(self):
        t = self.view
        cmd = t.request("mode", "section")
        self.assertTrue(t.acknowledge(cmd))
        self.assertEqual(t.mode(), "section")
        t.set_position(179, playing=True)
        a, b = t.loop_span()
        t.set_position(a+(t.position()+1-a) % (b-a))
        self.assertEqual(t.position(), 120)
        requests = []
        t.command_requested.connect(requests.append)
        QTest.keyClick(t, Qt.Key_M)
        QTest.keyClick(t, Qt.Key_Space)
        t.hide()
        self.assertTrue(t.is_playing())
        self.assertFalse(requests)


if __name__ == "__main__":
    unittest.main(verbosity=2)
