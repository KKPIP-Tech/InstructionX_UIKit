# -*- coding: utf-8 -*-
"""三角标记的可点击区域随密度变化，距离相近时以最近尖端为准。"""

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

from _media_wait import until
from InstructionX_UIKit.components import MediaTimeline
from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.media import MediaClip, MediaMarker, MediaTrack, MediaSequence


class Markers(unittest.TestCase):
    def setUp(self):
        self.t = t = MediaTimeline(overview=False)
        t.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(t.close)
        t.set_sequence(MediaSequence(60, (MediaTrack("v", story=True),),
                       (MediaClip("c", "v", 0, 300),), (MediaMarker("a", 100), MediaMarker("b", 110))))
        t.resize(1000, 782)
        t.show()
        self.v = t.viewport()
        self.d = DensityManager(t)
        until(lambda: len(self.v.lanes.marks) == 2)

    def test_compact_target(self):
        for mode, size in (("touch", 44), ("compact", 28), ("standard", 32)):
            self.d.apply(mode)
            self.v.redraw()
            until(lambda: self.v.lanes.marks[0][0].width() == size)
            box, key = self.v.lanes.marks[0]
            self.assertEqual(box.height(), size)
            self.assertEqual(key, "a")

    def test_nearest_triangle(self):
        t, v = self.t, self.v
        self.d.apply("touch")
        until(lambda: v.lanes.marks[0][0].width() == 44)
        a, b = [box.center() for box, key in v.lanes.marks]
        self.assertTrue(24 <= b.x()-a.x() <= 38)
        pos = ((a+b)/2).toPoint()+QPoint(1, 0)
        QTest.mouseClick(v, Qt.LeftButton, pos=pos)
        until(t.review_visible)
        self.assertEqual(t._review.current, "b")
        r = t._review
        until(lambda: len(getattr(r, "hits", ())) == 2)
        a, b = [x[0].center() for x in r.hits]
        QTest.mouseClick(v, Qt.LeftButton, pos=((a+b)/2).toPoint()-QPoint(1, 0))
        self.assertEqual(r.current, "a")


if __name__ == "__main__":
    unittest.main(verbosity=2)
