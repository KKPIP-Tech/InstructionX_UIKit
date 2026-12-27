# -*- coding: utf-8 -*-
"""验证 NV12 原始双平面的写时复制、硬件通道顺序和跨帧缓存。"""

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
from InstructionX_UIKit.media import ComparisonFrame, ComparisonMapping, MediaFrame, NV12
from InstructionX_UIKit.components import VideoViewer


def fill(y, uv, n):
    a, b = y.bits(), uv.bits()
    for i in range(y.height()):
        value = (n+i//(y.height()//2)*60) % 200 + 30
        a[i*y.bytesPerLine():(i+1)*y.bytesPerLine()] = bytes([value])*y.bytesPerLine()
    for i in range(uv.height()):
        offset = i*uv.bytesPerLine()
        half = y.width()//2-1
        b[offset:offset+half] = bytes([71, 140+n % 52])*(half//2)
        b[offset+half:offset+y.width()] = bytes([188, 95])*(half//2+1)


class Images(unittest.TestCase):
    def setUp(self):
        self.y = QImage(162, 80, QImage.Format_Grayscale8)
        self.uv = QImage(81, 40, QImage.Format_Grayscale16)
        fill(self.y, self.uv, 29)

    def test_snapshot(self):
        y, uv = self.y, self.uv
        original = NV12.from_images(y, uv)
        self.assertEqual((original.y_stride, original.uv_stride), (164, 164))
        self.assertEqual((original.y.cacheKey(), original.uv.cacheKey()), (y.cacheKey(), uv.cacheKey()))
        ref = NV12(y.width(), y.height(), bytes(y.constBits()), bytes(uv.constBits()), 164, 164)
        fill(y, uv, 128)
        self.assertNotEqual(original.y.cacheKey(), y.cacheKey())
        self.assertNotEqual(original.uv.cacheKey(), uv.cacheKey())
        self.assertEqual(ref.to_image(), original.to_image())
        self.assertNotEqual(original.to_image(), NV12.from_images(y, uv).to_image())

    def test_shape(self):
        with self.assertRaises(TypeError):
            NV12.from_images(bytes(4), bytes(2))
        with self.assertRaises(ValueError):
            NV12.from_images(self.uv, self.y)
        for bad in (QImage(), self.y, QImage(81, 40, QImage.Format_Grayscale8),
                    QImage(80, 40, QImage.Format_Grayscale16), QImage(81, 39, QImage.Format_Grayscale16)):
            with self.assertRaises(ValueError):
                NV12.from_images(self.y, bad)
        for stride in (162, 168, 164.0):
            with self.assertRaises(ValueError):
                NV12(162, 80, self.y, self.uv, stride, 164)

    def test_comparison(self):
        self.y.setDevicePixelRatio(2.)
        self.uv.setDevicePixelRatio(2.)
        first = NV12.from_images(self.y, self.uv)
        self.assertEqual((first.y.devicePixelRatio(), first.uv.devicePixelRatio()), (1, 1))
        alt = NV12(162, 80, bytes(self.y.constBits()), bytes(self.uv.constBits()), 164, 164)
        a = ComparisonFrame(MediaFrame(first, "A"), "A", "linear", "common")
        b = ComparisonFrame(MediaFrame(alt, "B"), "B", "linear", "common")
        side = ComparisonMapping((a, b), (324, 80), mode="side_by_side")
        diff = ComparisonMapping((a, b), (162, 80), mode="difference")
        for x, y in ((.5, .5), (161.5, 79.5), (95.5, 24.5), (2.5, 71.5)):
            c = side.color_at(x, y)
            self.assertIsNotNone(c)
            self.assertEqual(c, side.color_at(x+162, y))
            self.assertEqual(diff.color_at(x, y), (0, 0, 0))
        v = VideoViewer()
        self.addCleanup(v.close)
        v.set_pair(a, b)
        previews = [label.pixmap().toImage() for label in v._compare.thumbs]
        self.assertFalse(previews[0].isNull())
        self.assertEqual(*previews)

    def test_round_trip(self):
        v = VideoViewer(controls=False)
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(648, 320)
        v.show()
        hw = APP.platformName() not in ("offscreen", "minimal", "minimalegl")
        for k in (5, 17, 23, 51):
            fill(self.y, self.uv, k)
            src = NV12.from_images(self.y, self.uv)
            ref = src.to_image()
            v.set_frame(src, frame_id=k)
            fill(self.y, self.uv, k+60)
            until(lambda: v.displayed_frame is not None and v.displayed_frame.frame_id == k)
            surface = v._picture.surface
            if hw:
                self.assertEqual(v.render_stats()["backend"], "rhi")
            image = surface.grabFramebuffer() if hw else surface.grab().toImage()
            for x, y in ((.25, .25), (.75, .25), (.25, .75), (.75, .75)):
                actual = image.pixelColor(int(image.width()*x), int(image.height()*y))
                desired = ref.pixelColor(int(162*x), int(80*y))
                for a, b in zip(actual.getRgb(), desired.getRgb()):
                    self.assertLessEqual(abs(a-b), 2, (x, y, actual, desired))


if __name__ == "__main__":
    unittest.main(verbosity=2)
