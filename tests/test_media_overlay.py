# -*- coding: utf-8 -*-
"""检视器源坐标与遮罩输出在两套主题下的一致性。"""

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

from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.components.dialog import overlay_color
from InstructionX_UIKit.media import MediaMask, mask_coverage


class Overlay(unittest.TestCase):
    def setUp(self):
        self.theme = ThemeManager.instance()
        self.addCleanup(self.theme.set_mode, self.theme.mode)
        self.viewer = v = VideoViewer(controls=False, backend="raster")
        self.addCleanup(v.close)
        v.resize(960, 600)
        image = QImage(960, 540, QImage.Format_RGBA8888)
        image.fill(QColor(147, 184, 188))
        self.image = image
        v.set_frame(image)
        v.show()
        APP.processEvents()

    def sample(self, x, y):
        APP.processEvents()
        image = self.viewer.grab().toImage()
        dpr = image.devicePixelRatio()
        return image.pixelColor(round(x*dpr), round(y*dpr)).getRgb()[:3]

    def assert_shade(self, x, y, coverage):
        base = self.image.pixelColor(0, 0).getRgb()
        shade = overlay_color()
        alpha = shade.alphaF()*(1-coverage)
        rgb = self.sample(x, y)
        for a, b, c in zip(base, shade.getRgb(), rgb):
            self.assertAlmostEqual(c, a*(1-alpha)+b*alpha, delta=2)
            if coverage < .9:
                self.assertLess(c, a)

    def test_m01_4_crop_to_node(self):
        v = self.viewer
        v.set_frame(self.image, source_size=(3840, 2160), crop=(500, 196, 3072, 1728))
        v.set_tool("pen")
        APP.processEvents()
        QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=QPoint(480, 300))
        pt = v.mask_draft().nodes[0].point
        self.assertEqual(pt, (2036, 1060))
        self.assertEqual(v.map_from_source(pt), (480, 300))

    def test_m02_4_composite(self):
        v = self.viewer
        a = MediaMask.shape("rectangle", (50, 20), (760, 500), opacity=.8)
        for op, amount in (("add", .85), ("subtract", .60), ("intersect", .20)):
            b = MediaMask.shape("rectangle", (240, 100), (910, 500), opacity=.25, combine=op)
            self.assertTrue(v.set_masks((a, b), reset=True))
            reference = mask_coverage((a, b), (960, 540))
            self.assertAlmostEqual(float(reference[270, 480]), amount, places=6)
            for mode in ("light", "dark"):
                self.theme.set_mode(mode)
                self.assert_shade(480, 300, float(reference[270, 480]))
                self.assert_shade(10, 52, 0)
        v.set_mask_options(visible=False)
        self.assert_shade(480, 300, 1)

    def test_crop_background(self):
        v = self.viewer
        v.set_tool("crop")
        self.assertTrue(v.set_bounds((150, 106, 600, 360)))
        for mode in ("light", "dark"):
            self.theme.set_mode(mode)
            self.assert_shade(48, 84, 0)
            self.assert_shade(270, 239, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
