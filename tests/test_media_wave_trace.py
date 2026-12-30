# -*- coding: utf-8 -*-
"""波形上下溢出、缩放后跨列连线和两声道之间的边界。"""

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

from PySide6.QtCore import QRectF
from InstructionX_UIKit.components.media_waveform import _envelope
from InstructionX_UIKit.media import PeakBlock


class Envelope(unittest.TestCase):
    def setUp(self):
        self.area = QRectF(12, 24, 240, 60)
        self.parts, self.paths = [], []

    def lines(self, lines, color, width):
        self.parts.extend((color, *item) for item in lines)

    def polygon(self, points, **kwargs):
        self.paths.append(tuple(points))

    def test_both_extrema_in_one_column(self):
        _envelope(self, self.area, [(15, -1.5, 2., 82, 81)], 1, 1., "primary")
        alarms = [line for line in self.parts if line[0] == "danger"]
        self.assertEqual(len(alarms), 2)
        self.assertEqual({y for line in alarms for y in line[2::2]}, {24, 28, 80, 84})

    def test_small_scale_does_not_leak_into_neighbours(self):
        block = PeakBlock(0, [0., 2., 1.5, -4., -3., -.1])
        for dpr in [1., 1.5, 2.]:
            self.paths.clear()
            _envelope(self, self.area, block.columns(0, 6, int(240*dpr)), dpr, .5, "primary")
            self.assertTrue(self.paths)
            for path in self.paths:
                self.assertTrue(all(self.area.contains(x, y) for x, y in path))
        self.assertEqual(block.maximum[3], -4)

    def test_same_pixel_gap_has_no_bridge(self):
        data = PeakBlock(0, [0., .2, float("nan"), -.2, -.3, -.5])
        _envelope(self, self.area, data.columns(0, 6, 240), 1, 1., "primary")
        self.assertEqual([len(path) for path in self.paths], [2, 3])
        self.assertLess(self.paths[0][-1][0], self.paths[1][0][0])

    def test_one_sample_per_column_silence_is_continuous(self):
        block = PeakBlock(0, [0.]*240)
        _envelope(self, self.area, block.columns(0, 240, 240), 1, 1., "primary")
        self.assertTrue(any(path[0][0] <= 13 and path[-1][0] >= 251 for path in self.paths))
        self.assertTrue(all(y == self.area.center().y() for path in self.paths for x, y in path))
        self.assertFalse(any(c == "danger" for c, *_ in self.parts))

if __name__ == "__main__":
    unittest.main(verbosity=2)
