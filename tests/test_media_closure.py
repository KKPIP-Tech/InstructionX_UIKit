# -*- coding: utf-8 -*-
"""钢笔首点闭合提示和密集锚点点击优先级。"""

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

from PySide6.QtCore import QPointF
from InstructionX_UIKit import T
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MaskNode, MediaMask
from _media_wait import until


class Closure(unittest.TestCase):
    def setUp(self):
        self.v = v = VideoViewer(controls=False)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(v.close)
        v.resize(640, 360)
        img = QImage(v.size(), QImage.Format_RGBA8888)
        img.fill(Qt.darkGray)
        v.set_frame(img)
        v.set_tool("pen")
        v.show()
        until(v._ready, 10)

    def center(self, pos):
        v = self.v
        APP.processEvents()
        if APP.platformName() in ("offscreen", "minimal"):
            img = v.grab().toImage()
        else:
            self.assertEqual(v.render_stats()["backend"], "rhi")
            img = v._picture.surface.grabFramebuffer()
        return img.pixelColor(round(pos.x()*img.width()/v.width()), round(pos.y()*img.height()/v.height()))

    def test_closure_hint(self):
        a, b, c = QPoint(90, 80), QPoint(355, 80), QPoint(400, 238)
        v = self.v
        for pt in (a, b, a):
            QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=pt)
        self.assertFalse(v.mask_draft().closed)
        self.assertEqual(len(v.mask_draft().nodes), 2)
        self.assertEqual(self.center(a), QColor(T("color.bg.base")))
        QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=c)
        self.assertEqual(self.center(a), QColor(T("color.primary")))
        self.assertEqual(self.center(c), QColor(T("color.primary")))
        self.assertEqual(self.center(b), QColor(T("color.bg.base")))
        QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=a)
        self.assertTrue(v.mask_draft().closed)
        self.assertIsNone(v._masks.closure_node(v.mask_draft()))

    def test_overlapping_points(self):
        v = self.v
        layers = tuple(MediaMask((MaskNode((x, 80), id="top"), (400, 80), (180, 240)), id=str(x))
                       for x in (90, 94, 101))
        v.set_masks(layers)
        v.set_tool("mask")
        v.select_node("90", "top")
        self.assertEqual(v._masks._nearest(QPointF(94, 80))[1].id, "90")
        self.assertEqual(v._masks._nearest(QPointF(101, 80))[1].id, "101")


if __name__ == "__main__":
    unittest.main(verbosity=2)
