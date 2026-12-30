# -*- coding: utf-8 -*-
"""检查真实 RHI 遮罩、变换与局部纹理上传。离屏仅检验软件视觉结果。"""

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


from dataclasses import replace
from math import sin, cos, tau
from _media_wait import until
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.components.dialog import overlay_color
from InstructionX_UIKit.media import MediaMask, mask_coverage


class MaskImage(unittest.TestCase):
    def setUp(self):
        self.real = APP.platformName() not in ("offscreen", "minimal")
        self.theme = ThemeManager.instance()
        self.addCleanup(self.theme.set_mode, self.theme.mode)
        self.viewer = v = VideoViewer(controls=False)
        self.addCleanup(v.close)
        v.resize(640, 360)
        self.image = QImage(320, 180, QImage.Format_RGBA8888)
        self.image.fill(QColor(173, 201, 214))
        v.set_frame(self.image, source_size=(640, 360))
        self.path = MediaMask([(320+126*cos(i*tau/64), 180+96*sin(i*tau/64))
                               for i in range(64)], feather_px=14)
        v.set_masks([self.path])
        v.show()
        until(v._ready)
        self.surface = v._picture.surface

    def snap(self):
        v = self.viewer
        APP.processEvents()
        until(v._ready)
        if self.real:
            self.assertEqual(v.render_stats()["backend"], "rhi", v.render_stats())
            return self.surface.grabFramebuffer()
        return v.grab().toImage()

    def check(self, snapshot, xy, covered):
        pt = self.viewer.map_from_source(xy)
        screen = tuple(round(x*d/length) for x, d, length in
                       zip(pt, (snapshot.width(), snapshot.height()), (640, 360)))
        rgb = snapshot.pixelColor(*screen).getRgb()
        shade = overlay_color()
        weight = shade.alphaF()*(1-covered)
        for expected, tone, actual in zip(self.image.pixelColor(0, 0).getRgb()[:3], shade.getRgb(), rgb):
            self.assertAlmostEqual(actual, (1-weight)*expected+weight*tone, delta=5)

    def test_feather_change(self):
        v = self.viewer
        mask = self.path
        for i in range(2):
            frame = self.snap()
            ref = mask_coverage([mask], (640, 360))
            for x in (320, 435, 455, 510):
                self.check(frame, (x, 180), ref[180, x])
            if not i:
                mask = mask.with_node(0, replace(mask.nodes[0], point=(492, 180)))
                v.set_masks((mask,), revision=1)
        if self.real:
            size = v.render_stats()["mask_bytes"]
            self.assertTrue(640*360 < size < 640*360*1.1, size)
        v.set_view(zoom=1.25, pan=(12, 6))
        other = self.snap()
        self.check(other, (320, 180), 1)
        self.check(other, (510, 180), 0)
        if self.real:
            self.assertEqual(v.render_stats()["mask_bytes"], size)
            self.assertEqual(v.render_stats()["uploads"], 1)

    def test_mix_and_hide(self):
        v = self.viewer
        other = MediaMask.shape("ellipse", (250, 112), (398, 233), combine="subtract", opacity=.68)
        v.set_masks((self.path, other), revision=1)
        for mode in ("light", "dark"):
            self.theme.set_mode(mode)
            frame = self.snap()
            self.check(frame, (320, 180), .32)
            self.check(frame, (80, 70), 0)
        v.set_mask_options(visible=False)
        self.check(self.snap(), (80, 70), 1)
        v.set_mask_options(visible=True)
        self.check(self.snap(), (80, 70), 0)
        v.set_masks((), revision=2)
        self.check(self.snap(), (80, 70), 1)



if __name__ == "__main__":
    unittest.main(verbosity=2)
