# -*- coding: utf-8 -*-
"""用实际像素检查节点、切线和开放路径末段，拾取使用同一视图。"""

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
from PySide6.QtCore import QPointF
from InstructionX_UIKit import T
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaMask


class Handles(unittest.TestCase):
    def setUp(self):
        self.real = APP.platformName() not in ("offscreen", "minimal")
        self.viewer = v = VideoViewer(controls=False)
        self.addCleanup(v.close)
        v.resize(640, 360)
        self.image = QImage(640, 360, QImage.Format_RGBA8888)
        self.image.fill(QColor(147, 133, 122))
        v.set_frame(self.image)
        self.mask = MediaMask.shape("ellipse", (120, 100), (520, 260))
        v.set_masks((self.mask,))
        v.set_tool("mask")
        v.show()
        until(v._ready)
        self.surface = v._picture.surface

    def snap(self):
        APP.processEvents()
        v = self.viewer
        until(v._ready)
        if self.real:
            self.assertEqual(v.render_stats()["backend"], "rhi", v.render_stats())
            return self.surface.grabFramebuffer()
        return v.grab().toImage()

    def check(self, image, position, color):
        projected = self.viewer.map_from_source(position)
        xy = [int(round(a*b/d-.5)) for a, b, d in zip(projected, (image.width(), image.height()), (640, 360))]
        rgb = image.pixelColor(*xy).getRgb()
        self.assertLessEqual(max(abs(a-b) for a, b in zip(rgb, color.getRgb())), 8, (xy, rgb, color))

    def test_selection_and_curve(self):
        v = self.viewer
        paper, ink = QColor(T("color.bg.base")), QColor(T("color.primary"))
        node = self.mask.nodes[0]
        self.check(self.snap(), node.point, paper)
        v.select_node(self.mask.id, node.id)
        frame = self.snap()
        self.check(frame, node.point, ink)
        self.check(frame, (node.point[0]+node.outgoing[0], node.point[1]), ink)
        v.set_view(zoom=1.45, pan=(20, 13))
        self.check(self.snap(), node.point, ink)
        v.set_mask_options(visible=False)
        self.check(self.snap(), node.point, self.image.pixelColor(0, 0))

    def test_pen_and_edit(self):
        v = self.viewer
        v.set_masks((), revision=1)
        v.set_tool("pen")
        QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=QPoint(87, 60))
        v._masks.move(QPointF(241, 60))
        image = self.snap()
        self.assertNotEqual(image.pixelColor(int(160*image.width()/640), int(60*image.height()/360)),
                            self.image.pixelColor(0, 0))
        v.cancel_edit()
        self.check(self.snap(), (160, 60), self.image.pixelColor(0, 0))
        v.set_tool("mask")
        v.set_masks((self.mask,), revision=2)
        self.snap()
        requests = []
        v.mask_edit_requested.connect(requests.append)
        QTest.mousePress(v.viewport(), Qt.LeftButton, pos=QPoint(320, 100))
        v._masks.move(QPointF(330, 118))
        self.check(self.snap(), (330, 118), QColor(T("color.primary")))
        QTest.mouseRelease(v.viewport(), Qt.LeftButton, pos=QPoint(330, 118))
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].after.nodes[0].point, (330, 118))



if __name__ == "__main__":
    unittest.main(verbosity=2)
