# -*- coding: utf-8 -*-
"""波形采样精度、极值、过零、版本化图块与手势。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from _media_wait import until
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

import numpy as np
from InstructionX_UIKit.media import PeakBlock
from InstructionX_UIKit.components import AudioWaveform


class WaveTests(unittest.TestCase):
    def setUp(self):
        self.w = AudioWaveform()
        self.w.resize(880, 408)
        self.w.set_source("a", sample_rate=48000, channels=("L", "R"), length=768000)
        self.w.show()
        QTest.qWait(26)
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.close)

    def test_drag_backward(self):
        w, v = self.w, self.w.viewport()
        events = []
        w.range_requested.connect(events.append)
        self.assertEqual(v.field().width(), 800)
        p, q = QPoint(564, 100), QPoint(314, 100)
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, p)
        QTest.mouseMove(v, q)
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, q)
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0].start, events[0].end), (240000, 480000))
        self.assertEqual(events[0].channels, ("L", "R"))
        self.assertIsNone(w.selection())
        w.set_selection((240000, 480000))
        self.assertIn("240000", w._summary.text())
        self.assertEqual(len(events), 1)

    def test_impulses_and_gap(self):
        data = np.zeros(8192)
        data[1999], data[2000] = -.8, .9
        one = PeakBlock(0, data).columns(0, 8192, 1)[0]
        self.assertAlmostEqual(one[1], -.8)
        self.assertAlmostEqual(one[2], .9)
        self.assertEqual(one[3:], (1999, 2000))
        data[4000:4080] = np.nan
        block = PeakBlock(0, data)
        self.assertEqual(block.missing, 80)
        self.assertEqual(len(block.columns(0, 8192, 1)), 2)
        self.w.put_peaks("L", block)
        self.assertIn("80", self.w._summary.text())
        np.testing.assert_allclose(PeakBlock(100, [.3, .2, .5]).columns(100, 103, 1)[0][1:3], [.2, .5])

    def test_crossings(self):
        v = np.ones(212)
        v[97] = v[103] = 0
        self.w.set_snap_radius(4)
        self.assertEqual(self.w.snap_sample(100), 100)
        self.w.put_peaks("L", PeakBlock(0, v))
        self.assertEqual(self.w.snap_sample(100), 97)
        v[98] = np.nan
        self.w.put_peaks("L", PeakBlock(0, v))
        self.assertEqual(self.w.snap_sample(100), 103)
        v[101] = np.nan
        self.w.put_peaks("L", PeakBlock(0, v))
        self.assertEqual(self.w.snap_sample(100), 100)
        self.assertEqual(PeakBlock(11, [-.3, .2, .5]).zero_crossing(13, 2), 12)

    def test_moving_preserves_duration(self):
        w = self.w
        w.set_source("b", sample_rate=48000, length=480000, channels=("L",))
        w.set_selection((360000, 456000))
        events = []
        w.range_requested.connect(events.append)
        p = QPoint(744, 120)
        QTest.mousePress(w.viewport(), Qt.LeftButton, Qt.NoModifier, p)
        QTest.mouseRelease(w.viewport(), Qt.LeftButton, Qt.NoModifier, p+QPoint(80, 0))
        self.assertEqual((events[0].start, events[0].end), (384000, 480000))

    def test_late_block_and_raw_zoom(self):
        w = self.w
        cmds, cancelled = [], []
        w.peaks_requested.connect(cmds.append)
        w.request_cancelled.connect(cancelled.append)
        w.set_source("next", sample_rate=48000, length=768000, channels=("L",))
        until(lambda: bool(cmds))
        req = cmds[-1]
        self.assertGreater(req.bucket, 1)
        w.set_window(0, 256)
        until(lambda: req in cancelled and cmds[-1].bucket == 1)
        self.assertIn(req, cancelled)
        self.assertEqual(cmds[-1].bucket, 1)
        self.assertTrue(w.put_peaks("L", PeakBlock(0, np.zeros(cmds[-1].end)), request=cmds[-1]))
        w.set_source("new", sample_rate=48000, length=768000, channels=("L",))
        self.assertFalse(w.put_peaks("L", PeakBlock(0, np.zeros(req.end)), request=req))


if __name__ == "__main__":
    unittest.main(verbosity=2)
