# -*- coding: utf-8 -*-
"""非均匀色度和独立行跨度。真实设备读回与软件参考按原片内部区域逐个核对。"""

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
from InstructionX_UIKit.media import NV12
from InstructionX_UIKit.components import VideoViewer


def planes(w, h, sy, sc, phase=0):
    y, uv = bytearray([255])*sy*h, bytearray([0])*sc*(h//2)
    for i in range(h):
        for j in range(w):
            y[i*sy+j] = 45+((i//(h//2)*43+j//(w//2)*75+phase) % 150)
    for i in range(h//2):
        for j in range(0, w, 2):
            uv[i*sc+j] = 80+20*(i//(h//4))+30*(j//(w//2))
            uv[i*sc+j+1] = 193-60*(i//(h//4))-68*(j//(w//2))
    return bytes(y), bytes(uv)


class Upload(unittest.TestCase):
    def test_padded_independent_color_planes(self):
        v = VideoViewer(controls=False)
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(640, 320)
        v.show()
        hardware = APP.platformName() not in ("offscreen", "minimal", "minimalegl")
        images = []
        for i, (sy, sc) in enumerate(((160, 160), (176, 164), (165, 168), (166, 179), (192, 160))):
            with self.subTest(y=sy, uv=sc):
                values = planes(160, 80, sy, sc, i*7)
                frame = NV12(160, 80, *values, sy, sc, i % 2 == 0, ("bt601", "bt709", "bt2020")[i % 3])
                reference = frame.to_image()
                self.assertTrue(v.set_frame(frame, frame_id=i))
                until(lambda: v.displayed_frame is not None and v.displayed_frame.frame_id == i)
                surface = v._picture.surface
                if hardware:
                    self.assertEqual(v.render_stats()["backend"], "rhi", v.render_stats())
                    image = surface.grabFramebuffer()
                else:
                    image = surface.grab().toImage()
                images.append(image.cacheKey())
                for x, y in ((.25, .25), (.75, .25), (.25, .75), (.75, .75)):
                    actual = image.pixelColor(int(image.width()*x), int(image.height()*y))
                    desired = reference.pixelColor(int(160*x), int(80*y))
                    for a, b in zip(actual.getRgb(), desired.getRgb()):
                        self.assertLessEqual(abs(a-b), 2, (x, y, actual, desired))
        self.assertEqual(len(set(images)), 5)
        if hardware:
            number = v.render_stats()["uploads"]
            v.set_view(zoom=1.3)
            until(lambda: v._shown.view.zoom == 1.3)
            self.assertEqual(number, v.render_stats()["uploads"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
