# -*- coding: utf-8 -*-
"""可控时钟和汇总样本验证峰值保持、断流和复位竞态。"""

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

from tests._worker import in_worker
from math import isinf
from InstructionX_UIKit.components import AudioLevelMeter
from InstructionX_UIKit.media import Channel, ChannelLayout, MeterBlock


class LevelTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.m = m = AudioLevelMeter(clock=lambda: self.now)
        m.set_channels(ChannelLayout(4, (Channel(7, "L"), Channel(9, "L"))))
        self.addCleanup(m.deleteLater)
        self.addCleanup(m.close)

    def put(self, first, count, db, hot=False):
        x = 10**(db/20)
        self.assertTrue(self.m.push_levels(MeterBlock(4, first, count, (x, x), (x*x*count, x*x*count),
                                                    (hot, hot))))

    def test_blocks(self):
        m = self.m
        self.assertEqual(m.stream_state(), "waiting")
        a = MeterBlock(4, 0, 1, (1., 0.), (1., 0.), (True, False))
        b = MeterBlock(4, 1, 3, (0., 0.), (0., 0.))
        self.assertTrue(m.push_levels(a))
        self.assertFalse(m.push_levels(a))
        self.assertTrue(m.push_levels(b))
        m.refresh()
        self.assertEqual(m.stream_state(), "receiving")
        r = m.reading(7)
        self.assertEqual((round(r.rms_db, 1), r.held_db, r.last_clip), (-6., 0., 0))
        m.set_mode("rms")
        self.assertTrue(isinf(m.reading(9).peak_db))
        self.assertEqual(m.reading(7).held_db, 0.)

    def test_clock(self):
        self.put(0, 1, -6)
        self.m.refresh()
        for i in range(1, 36):
            self.now = i*.05
            self.put(i, 1, -30)
            if i % 4 == 0:
                self.m.refresh()
        self.m.refresh()
        self.assertAlmostEqual(self.m.reading(7).held_db, -11.)
        self.m.set_paused(True)
        self.now = 600.
        self.m.refresh()
        self.assertAlmostEqual(self.m.reading(7).held_db, -11.)
        self.m.set_paused(False)
        self.assertAlmostEqual(self.m.reading(7).held_db, -11.)

    def test_clip_after_reset(self):
        m = self.m
        self.put(0, 1000, 0., True)
        cmd = m.request_reset((7,))
        self.assertEqual(cmd.through, 999)
        self.assertIsNone(m.request_reset((7,)))
        m.push_levels(MeterBlock(4, 1000, 50, (1., .3), (1., .2), (True, False), (1001, None)))
        self.assertTrue(m.reset_through(cmd))
        self.assertEqual(m.reading(7).last_clip, 1001)
        self.assertEqual(m.reading(9).last_clip, 999)
        self.assertFalse(m.reset_through(cmd))
        cmd = m.request_reset((7,))
        m.reset_through(cmd, accepted=False)
        self.assertEqual(m.reading(7).last_clip, 1001)
        m.reset_through(m.request_reset())
        self.assertIsNone(m.reading(7).last_clip)

    def test_layout_and_stall(self):
        self.put(0, 1, 0., True)
        m = self.m
        old = m.inbox()
        cmd = m.request_reset()
        self.assertTrue(m.set_channels(ChannelLayout(5, (Channel(9, "L"),)), running=True))
        self.now = .251
        m.refresh()
        self.assertEqual(m.stream_state(), "stalled")
        self.assertFalse(m.reset_through(cmd))
        self.assertFalse(m.push_levels(MeterBlock(4, 10, 1, (1, 1), (1, 1))))
        old.push(MeterBlock(4, 11, 1, (1, 1), (1, 1)), self.now)
        m.refresh()
        self.assertIsNone(m.reading(9))
        m.push_levels(MeterBlock(5, 0, 8, (0.,), (0.,)))
        m.refresh()
        self.assertEqual(m.stream_state(), "receiving")
        self.assertEqual(m.reading(9).held_db, -float("inf"))

    def test_thread_and_stable_slots(self):
        m = self.m
        inbox = m.inbox()
        slots = set(map(id, (inbox._pending, inbox._out)))
        def collect():
            for i in range(2048):
                block = MeterBlock(4, i, 1, (.2, .5), (.04, .25), (i == 1, False))
                self.assertTrue(inbox.push(block, 0.))
        in_worker(collect)
        m.refresh()
        self.assertEqual(m.reading(7).last_clip, 1)
        self.assertEqual(m.reading(9).last_sample, 2047)
        self.assertEqual(slots, set(map(id, (inbox._pending, inbox._out))))
        m.show()
        APP.processEvents()
        self.assertTrue(m._timer.isActive())
        m.hide()
        self.assertFalse(m._timer.isActive())


if __name__ == "__main__":
    unittest.main(verbosity=2)
