# -*- coding: utf-8 -*-
"""音频边界与视频选帧事务保持一致，生产与消费之间不丢单样本峰。"""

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


from math import log10, sqrt
from threading import Thread
from InstructionX_UIKit.components import AudioLevelMeter
from InstructionX_UIKit.media import Channel, ChannelLayout, MeterBlock


class HostClock(unittest.TestCase):
    def setUp(self):
        self.t = 0.
        self.meter = m = AudioLevelMeter(clock=lambda: self.t)
        self.addCleanup(m.close)
        self.assertTrue(m.auto_refresh())
        m.set_auto_refresh(False)
        self.assertTrue(m.set_channels(ChannelLayout(3, (Channel(11, "L"),)), running=True))
        self.inbox = m.inbox()
        self.slots = set(map(id, (self.inbox._pending, self.inbox._out)))

    def put(self, n, value=.1, hot=False):
        self.assertTrue(self.inbox.push(MeterBlock(3, n, 1, (value,), (value**2,), (hot,)), n*.001))

    def test_publish_during_render(self):
        self.put(0, .2)
        self.put(1, 1., True)
        self.put(2, .8)
        self.assertTrue(self.inbox.seal())
        result = []
        def producer():
            for n in range(3, 51):
                block = MeterBlock(3, n, 1, (.5,), (.25,), (n == 12,))
                result.append(self.inbox.push(block, n*.001))
        t = Thread(target=producer)
        t.start()
        t.join()
        self.assertEqual(result, [True]*48)
        self.assertFalse(self.inbox.seal())
        self.t = .05
        self.meter.refresh()
        row = self.meter.reading(11)
        self.assertEqual((row.last_sample, row.peak_db, row.last_clip), (2, 0., 1))
        self.assertAlmostEqual(row.rms_db, 20*log10(sqrt((.04+1.+.64)/3)))
        self.assertTrue(self.inbox.seal())
        self.meter.refresh()
        row = self.meter.reading(11)
        self.assertEqual((row.last_sample, row.held_db, row.last_clip), (50, 0., 12))
        self.assertAlmostEqual(row.rms_db, 20*log10(.5))
        self.assertEqual(self.slots, set(map(id, (self.inbox._pending, self.inbox._out))))

    def test_empty_cut_and_timeout(self):
        self.assertTrue(self.inbox.seal())
        self.put(1)
        self.meter.refresh()
        self.assertIsNone(self.meter.reading(11))
        self.meter.refresh()
        self.assertEqual(self.meter.reading(11).last_sample, 1)
        self.t = .3
        self.meter.refresh()
        self.assertEqual(self.meter.stream_state(), "stalled")

    def test_auto_mode_lifecycle(self):
        m = self.meter
        m.show()
        self.put(1)
        QTest.qWait(48)
        self.assertFalse(m._timer.isActive())
        self.assertIsNone(m.reading(11))
        m.set_auto_refresh(True)
        self.assertTrue(m._timer.isActive())
        for _ in range(50):
            if m.reading(11):
                break
            QTest.qWait(10)
        self.assertEqual(m.reading(11).last_sample, 1)
        m.hide()
        self.assertFalse(m._timer.isActive())
        m.set_auto_refresh(False)
        m.show()
        self.assertFalse(m._timer.isActive())
        m.set_paused(True)
        m.set_auto_refresh(True)
        self.assertFalse(m._timer.isActive())
        m.set_paused(False)
        self.assertTrue(m._timer.isActive())

    def test_switch_layout(self):
        self.put(0)
        self.inbox.seal()
        self.assertTrue(self.meter.set_channels(ChannelLayout(4, (Channel(11, "L"),))))
        self.assertFalse(self.meter.auto_refresh())
        self.meter.refresh()
        self.assertIsNone(self.meter.reading(11))
        self.assertTrue(self.meter.push_levels(MeterBlock(4, 0, 1, (.5,), (.25,))))
        self.meter.refresh()
        self.assertEqual(self.meter.reading(11).last_sample, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
