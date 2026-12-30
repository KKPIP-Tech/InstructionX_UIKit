# -*- coding: utf-8 -*-
"""波形按已知数据精度和到达顺序覆盖，统计可见片段的缺口。"""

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

import numpy as np
from InstructionX_UIKit.components import AudioWaveform
from InstructionX_UIKit.media import PeakBlock
from InstructionX_UIKit.i18n import tr


def summary():
    return PeakBlock(0, [-.9]*6, [.9]*6, bucket=4, low_index=range(0, 24, 4),
                     high_index=range(3, 24, 4))


class Wave(unittest.TestCase):
    def setUp(self):
        w = self.w = AudioWaveform()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.resize(860, 380)
        w.set_source("a", sample_rate=48000, channels=("L", "R"), length=24)
        self.gap = tr(w, "media.missingSamples", count=2)

    def test_window_clips_missing(self):
        w = self.w
        data = np.zeros(24)
        data[5:13] = np.nan
        w.put_peaks("L", PeakBlock(0, data))
        w.set_window(3, 7)
        self.assertIn(self.gap, w._summary.text())
        w.set_window(13, 24)
        self.assertNotIn(self.gap, w._summary.text())
        self.assertEqual(w._summary.text(), "")

    def test_partial_bucket_and_last_short_bucket(self):
        w = self.w
        w.put_peaks("L", PeakBlock(4, [float("nan")]*2, bucket=4, end=10,
                                   low_index=(4, 8), high_index=(4, 8)))
        for lo, hi, n in ((0, 24, 6), (5, 9, 4), (4, 5, 1), (8, 12, 2)):
            w.set_window(lo, hi)
            self.assertIn(tr(w, "media.missingSamples", count=n), w._summary.text())

    def test_overlap_repaired(self):
        w = self.w
        data = np.full(24, np.nan)
        w.put_peaks("L", PeakBlock(0, data))
        w.put_peaks("L", PeakBlock(2, [.25]*12))
        w.put_peaks("L", PeakBlock(10, [.75]*14))
        self.assertIn(self.gap, w._summary.text())
        points = w._columns("L", 0, 24, 24)
        self.assertEqual([c[0] for c in points], list(range(2, 24)))
        self.assertEqual([c[1] for c in points], [.25]*8+[.75]*14)

    def test_raw_beats_late_summary(self):
        w = self.w
        w.put_peaks("L", PeakBlock(8, [.25]*8))
        w.put_peaks("L", summary())
        points = w._columns("L", 0, 24, 24)
        self.assertEqual([c[0] for c in points], [0, 4, *range(8, 16), 16, 20])
        self.assertTrue(all(c[1:3] == (.25, .25) for c in points if 8 <= c[0] < 16))

    def test_detail_covers_part_of_column(self):
        w = self.w
        data = np.zeros(24)
        data[10] = 10
        data[23] = 1.
        w.put_peaks("L", PeakBlock(0, data))
        w.put_peaks("L", PeakBlock(9, [-.75]*4))
        points = w._columns("L", 0, 24, 1)
        self.assertEqual(min(c[1] for c in points), -.75)
        self.assertEqual(max(c[2] for c in points), 1.)
        self.assertTrue(all(10 not in c[3:] or c[2] == -.75 for c in points))

    def test_reference_refresh_and_raw_outside(self):
        w = self.w
        w.put_peaks("L", PeakBlock(0, [0.]*10))
        w.put_peaks("R", PeakBlock(14, [np.nan]*2))
        w.set_snap_radius(3)
        w.set_window(14, 24)
        self.assertIn(tr(w, "media.noSnap"), w._summary.text())
        w._channel.setCurrentIndex(1)
        self.assertIn(self.gap, w._summary.text())
        w.set_window(0, 12)
        self.assertNotIn(self.gap, w._summary.text())

    def test_receipt_preserves_user_input(self):
        w = self.w
        w.set_selection((1, 7))
        w._fields[0].setText("3")
        w._fields[1].setText("8")
        w.put_peaks("L", PeakBlock(0, [0.]*24))
        w.set_window(0, 16)
        self.assertEqual([f.text() for f in w._fields], ["3", "8"])
        self.assertEqual(w.selection(), (1, 7))

    def test_zero_crossing_across_adjacent_blocks(self):
        w = self.w
        w.set_snap_radius(4)
        w.put_peaks("L", PeakBlock(0, [1.]*12))
        w.put_peaks("L", PeakBlock(12, [-1.]*12))
        self.assertEqual(w.snap_sample(10), 12)
        self.assertEqual(w.snap_sample(14), 12)
        w.put_peaks("L", PeakBlock(11, [np.nan]))
        self.assertEqual(w.snap_sample(10), 10)
        self.assertEqual(w.snap_sample(14), 14)

    def test_adjacent_chunks_avoid_duplicate_fetch(self):
        w = self.w
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.put_peaks("L", PeakBlock(0, [0.]*10))
        w.put_peaks("L", PeakBlock(10, [0.]*14))
        out = []
        w.peaks_requested.connect(out.append)
        w.show()
        w._fetch()
        self.assertEqual([r.channel for r in out], ["R"])

    def test_different_resolutions_and_covered_gap(self):
        w = self.w
        w.put_peaks("L", summary())
        w.put_peaks("L", PeakBlock(8, [np.nan]*8))
        w.put_peaks("L", PeakBlock(9, [.1]*6))
        values = w._columns("L", 0, 24, 24)
        self.assertEqual([c[0] for c in values], [0, 4, *range(9, 15), 16, 20])
        self.assertIn(self.gap, w._summary.text())
        w.set_window(9, 15)
        self.assertEqual(w._summary.text(), "")

    def test_zero_crossing_does_not_jump_an_unloaded_block(self):
        w = self.w
        w.set_snap_radius(10)
        w.put_peaks("L", PeakBlock(0, [1.]*11))
        w.put_peaks("L", PeakBlock(12, [0.]*12))
        self.assertEqual(w.snap_sample(10), 10)
        self.assertEqual(w.snap_sample(12), 12)

if __name__ == "__main__":
    unittest.main(verbosity=2)
