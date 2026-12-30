# -*- coding: utf-8 -*-
"""真实字体下胶片时码不重叠，也不改变边界和刻线。"""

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
from InstructionX_UIKit.components import Filmstrip
from InstructionX_UIKit.media import MediaAsset
from InstructionX_UIKit.media._surface import Painter
from InstructionX_UIKit import T


class Probe(Painter):
    def __init__(self, view):
        self.view, self._fonts = view, {}
        self.labels, self.marks = [], []

    def text(self, rect, value, *args):
        self.labels.append((rect, value))

    def line(self, x, *args):
        self.marks.append(x)


class Ticks(unittest.TestCase):
    def setUp(self):
        self.strip = Filmstrip()
        self.strip.set_source(MediaAsset("s", "", 960, 60))
        self.addCleanup(self.strip.close)

    def test_width(self):
        v = self.strip.viewport()
        for width in (112, 220, 344, 448, 512, 920, 2840):
            p = Probe(v)
            r = QRectF(16, 52, width, 48)
            v._ticks(p, r)
            count = max(1, width//112)
            self.assertEqual(p.marks, [16+width*i/count for i in range(count+1)])
            self.assertAlmostEqual(p.labels[0][0].left(), r.left())
            if width > 216:
                self.assertAlmostEqual(p.labels[-1][0].right(), r.right())
            for box, label in p.labels:
                self.assertGreaterEqual(box.width(), p.text_width(label))
            for a, b in zip(p.labels, p.labels[1:]):
                self.assertGreaterEqual(b[0].left()-a[0].right(), T("layout.inline.gap"))
                self.assertNotEqual(a[1], b[1])

    def test_one_frame(self):
        self.strip.set_window(95, 96)
        v = self.strip.viewport()
        p = Probe(v)
        v._ticks(p, QRectF(16, 52, 1440, 36))
        self.assertEqual(len(p.labels), 2)
        self.assertGreater(len(p.marks), 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
