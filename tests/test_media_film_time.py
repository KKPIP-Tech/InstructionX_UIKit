# -*- coding: utf-8 -*-
"""按变速帧真实时间定位，保留源号偏移和排除端。"""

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
from InstructionX_UIKit.components import Filmstrip
from InstructionX_UIKit.media import MediaAsset


class FilmTime(unittest.TestCase):
    def setUp(self):
        self.strip = w = Filmstrip()
        self.addCleanup(w.close)
        self.source = MediaAsset("a", "", 3, 60, start=24, pts=(1, 1.02, 1.055), end_pts=1.08)
        w.set_source(self.source)
        w.resize(832, 400)
        w.show()
        APP.processEvents()

    def test_intervals(self):
        a = self.source
        self.assertEqual([a.frame_at(t) for t in (0, 1, 1.019, 1.02, 1.054, 1.055, 1.08, 3)],
                         [24, 24, 24, 25, 25, 26, 27, 27])
        v = self.strip.viewport()
        self.assertEqual([v.x(i) for i in (24, 25, 26, 27)], [16, 216, 566, 816])
        self.assertEqual([v.at(x) for x in (15, 215, 216, 565, 566, 815, 816)],
                         [24, 24, 25, 25, 26, 26, 26])
        w = self.strip
        self.assertTrue(w.set_window(25, 27))
        self.assertEqual(w._window.duration, Fraction(3, 50))
        self.assertTrue(w.set_window(24.5, 25.5))
        self.assertEqual(w._window.duration, Fraction(11, 400))

    def test_cuts_and_nonzero_start(self):
        w, v = self.strip, self.strip.viewport()
        w.set_source(self.source, cuts=(24, 25, 25, 30, 2))
        cells = [(a, b) for a, b, _ in v._cells(v.film())]
        self.assertEqual(cells, [(1, Fraction(51, 50)), (Fraction(51, 50), Fraction(27, 25))])
        w.set_window(25, 27)
        self.assertEqual(len(list(v._cells(v.film()))), 1)
        a = MediaAsset("c", "", 3, Fraction(30000, 1001), start=120)
        w.set_source(a)
        self.assertEqual(a.frame_at(a.at(121)), 121)
        self.assertEqual(a.frame_at(a.at(123)), 123)
        self.assertEqual(v.at(v.film().right()), 122)
        w.set_source(MediaAsset("d", "", 1, 60, start=55, pts=(5,), end_pts=5.1))
        self.assertEqual(v.at(v.film().center().x()), 55)
        self.assertEqual(len(list(v._cells(v.film()))), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
