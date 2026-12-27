# -*- coding: utf-8 -*-
"""只读同步图层的提交顺序、物理像素边界与缩放后失效。"""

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
from PySide6.QtCore import QRectF
from InstructionX_UIKit.components import VideoViewer


class FrameLayers(unittest.TestCase):
    def setUp(self):
        self.v = v = VideoViewer(controls=False)
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.close)
        self.image = QImage(640, 360, QImage.Format_RGBA8888)
        self.image.fill(Qt.black)
        v.set_frame(self.image)
        v.resize(640, 360)
        self.real = APP.platformName() not in ("offscreen", "minimal")
        v.show()
        until(v._ready, 7)
        self.log = []
        v.frame_drawn.connect(self.ready)

    def ready(self, frame):
        self.log.append(("ready", frame.frame_id))

    def draw(self, p, mapping):
        self.log.append(("draw", mapping.frame.frame_id))
        p.fillRect(0, 0, 640, 360, QColor(248, 110, 32, 128))

    def submit(self, n):
        self.v.set_frame(self.image, frame_id=n)
        until(lambda: self.v.displayed_frame and self.v.displayed_frame.frame_id == n, 7)

    def snap(self):
        APP.processEvents()
        if self.real:
            self.assertEqual(self.v.render_stats()["backend"], "rhi", self.v.render_stats())
            return self.v._picture.surface.grabFramebuffer()
        return self.v.grab().toImage()

    def check(self, image, x, y, rgb):
        a = image.pixelColor(int(x*image.width()/640), int(y*image.height()/360)).getRgb()
        self.assertLessEqual(max(abs(i-j) for i, j in zip(rgb, a)), 3, (a, rgb))

    def test_order_and_region(self):
        self.v.add_frame_layer(self.draw, bounds=lambda m: QRectF(m.frame.frame_id*60+.25, 39, 60, 20))
        self.submit(1)
        self.assertLess(self.log.index(("draw", 1)), self.log.index(("ready", 1)))
        image = self.snap()
        self.check(image, 82, 46, (124, 55, 16))
        self.check(image, 81, 314, (0, 0, 0))
        self.check(image, 125, 45, (0, 0, 0))
        self.submit(2)
        image = self.snap()
        self.check(image, 82, 46, (0, 0, 0))
        self.check(image, 146, 46, (124, 55, 16))
        self.assertTrue(self.v.remove_frame_layer(self.draw))
        self.assertFalse(self.v.remove_frame_layer(self.draw))
        self.check(self.snap(), 146, 46, (0, 0, 0))
        if self.real:
            self.assertNotIn("layerPixels", self.v._picture.surface.resources.objects)

    def test_cache_and_visibility(self):
        v = self.v
        v.add_frame_layer(self.draw, bounds=lambda m: QRectF(32, 40, 180, 60) if m.frame.frame_id < 5 else QRectF(),
                          cache_key=lambda m: m.frame.frame_id//3)
        self.submit(1)
        old = v.render_stats().get("layer_bytes")
        self.submit(2)
        if self.real:
            self.assertGreater(old, 0)
            self.assertNotIn(("draw", 2), self.log)
            self.assertEqual(old, v.render_stats()["layer_bytes"])
        self.submit(3)
        self.assertIn(("draw", 3), self.log)
        count = len(self.log)
        v.refresh_frame_layers()
        until(lambda: len(self.log) > count)
        count = len(self.log)
        v.set_view(zoom=1.5)
        until(lambda: len(self.log) > count)
        self.check(self.snap(), 108, 56, (124, 55, 16))
        v.set_state("offline")
        if self.real:
            self.check(self.snap(), 108, 56, (0, 0, 0))
        self.submit(4)
        self.check(self.snap(), 108, 56, (124, 55, 16))
        self.submit(5)
        self.check(self.snap(), 108, 56, (0, 0, 0))
        self.assertNotIn(("draw", 5), self.log)
        v.clear()
        self.assertIsNone(v.displayed_frame)


if __name__ == "__main__":
    unittest.main(verbosity=2)
