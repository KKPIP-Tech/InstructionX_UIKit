# -*- coding: utf-8 -*-
"""双帧侧栏收起后仍能精调、独立检查两帧和查询两侧时间。"""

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
from PySide6.QtGui import QAccessible
from _media_wait import until
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import ComparisonFrame, ComparisonMapping, MediaFrame


def sample(name, w, h, n):
    image = QImage(w, h, QImage.Format_RGBA8888)
    image.fill(Qt.blue if name == "A" else Qt.yellow)
    return ComparisonFrame(MediaFrame(image, name, n, Fraction(n, 60)), transfer="linear", space="rgb")


class Small(unittest.TestCase):
    def setUp(self):
        self.a, self.b = sample("A", 120, 180, 72), sample("B", 240, 100, 96)
        self.v = VideoViewer()
        self.v.setAttribute(Qt.WA_ShowWithoutActivating)
        self.v.resize(472, 402)
        self.v.set_pair(self.a, self.b)
        self.v.show()
        until(self.v._ready)
        self.p = self.v._compare

    def tearDown(self):
        self.v.close()
        self.v.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_hide_other_entirely(self):
        # 竖画幅中 A 的有效区域为 x=200..400。即使 B 更宽，隐藏侧也不能透过留白。
        for x in (100, 500):
            pair = (self.a, self.b)
            self.assertIsNone(ComparisonMapping(pair, (600, 300), split=1).hit(x, 150))
            self.assertEqual(ComparisonMapping(pair, (600, 300), split=0).hit(x, 150).side, "B")
        self.assertEqual(ComparisonMapping(pair, (600, 300), split=.5).hit(500, 150).side, "B")

    def test_compact(self):
        v, p = self.v, self.p
        events = []
        v.split_changed.connect(events.append)
        self.assertTrue(p.compact.isVisible())
        self.assertTrue(p.exact.isVisible())
        self.assertFalse(p.isVisible())
        self.assertEqual(v.width(), 472)
        for button, ratio, side in ((p.only_b, 0., "B"), (p.only_a, 1., "A"), (p.mid, .5, "B")):
            button.click()
            until(v._ready)
            self.assertEqual(v.split(), ratio)
            self.assertEqual(v.comparison().split, ratio)
            w, h = v.viewport().size().toTuple()
            self.assertEqual(v.map_to_source((w*.55, h*.5)).side, side)
        self.assertEqual(events, [0, 1, .5])
        set_language("en", root=v)
        self.assertEqual(p.only_b.text(), "B only")
        p.exact.setText("31.25")
        p.exact.editingFinished.emit()
        until(v._ready)
        self.assertEqual(events[-1], .3125)
        self.assertEqual(p.number.text(), "31.25")
        access = QAccessible.queryAccessibleInterface(p.exact)
        for part in ("31.25%", "1.2000", "1.6000"):
            self.assertIn(part, access.text(QAccessible.Description))
        p.exact.setText("NaN")
        p.exact.editingFinished.emit()
        self.assertEqual(p.exact.text(), "31.25")
        v.resize(924, 565)
        until(lambda: v._ready() and p.isVisible())
        self.assertFalse(p.compact.isVisible())
        self.assertEqual(p.number.text(), "31.25")
        v.set_split(.33)
        until(v._ready)
        self.assertEqual(len(events), 4)
        self.assertEqual(p.exact.text(), "33")

    def test_narrow_switch_after_show(self):
        v, p = self.v, self.p
        v.set_tool("pick")
        v.set_source_label("Cam 02 · "*26)
        v.set_frame(self.a.frame)
        set_language("en", root=v)
        v.resize(560, 522)
        until(v._ready)
        for width in (560, 428, 632, 948):
            v.resize(width, 528)
            until(v._ready)
            v.set_pair(self.a, self.b)
            until(v._ready)
            self.assertEqual(v.width(), width)
            self.assertNotEqual(p.compact.isVisible(), p.isVisible())
            self.assertEqual(p.compact.isVisible(), width < 680)
            v.set_tool("pick")
            until(v._ready)
            self.assertEqual(v.width(), width)
            self.assertFalse(p.isVisible() or p.compact.isVisible() or p.tab.isVisible())

    def test_mode_and_controls(self):
        p, v = self.p, self.v
        v.set_mode("side_by_side")
        until(v._ready)
        self.assertFalse(p.compact.isVisible())
        v.set_mode("wipe")
        until(v._ready)
        self.assertTrue(p.compact.isVisible())
        v.set_controls(False)
        until(lambda: v._ready() and v.viewport().size() == v.size())
        self.assertFalse(p.tab.isVisible())
        self.assertFalse(p.compact.isVisible())
        self.assertEqual(v.viewport().size(), v.size())
        v.set_controls(True)
        until(v._ready)
        self.assertTrue(p.compact.isVisible())
        v.set_tool("pick")
        self.assertFalse(p.compact.isVisible())
        self.assertFalse(p.tab.isVisible())


if __name__ == "__main__":
    unittest.main(verbosity=2)
