# -*- coding: utf-8 -*-
"""视频纹理与双平面像素验证。真实后端额外核对硬件回读，离屏核对软件结果。"""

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

from InstructionX_UIKit.media import NV12
from InstructionX_UIKit.components import VideoViewer


class VideoPlaneTests(unittest.TestCase):
    def test_invalid(self):
        for args in ((1, 2, bytes(4), bytes(2)), (2, 2, b"", bytes(2)),
                     (2, 2, bytes(4), bytes(2), 3, 2)):
            with self.assertRaises(ValueError):
                NV12(*args)

    def test_byte_ranges(self):
        for restricted in (True, False):
            lo, hi = (16, 235) if restricted else (0, 255)
            src = bytearray([lo, lo, hi, hi, 50, 51]*2)
            frame = NV12(4, 2, src, bytes([128, 128]*3), 6, 6, restricted)
            src[0] = hi
            data = frame.to_image()
            for row in range(2):
                self.assertEqual(data.pixelColor(0, row).red(), 0)
                self.assertEqual(data.pixelColor(3, row).blue(), 255)

    def test_plane_switch(self):
        viewer = VideoViewer(controls=False)
        viewer.setAttribute(Qt.WA_ShowWithoutActivating)
        viewer.resize(640, 400)
        image = QImage(640, 360, QImage.Format_RGBA8888)
        image.fill(QColor("cyan"))
        viewer.set_frame(image, frame_id=1)
        viewer.show()
        try:
            real = APP.platformName() not in ("minimal", "offscreen", "minimalegl")
            QTest.qWait(220 if real else 25)
            if real:
                self.assertEqual(viewer.render_stats()["backend"], "rhi", viewer.render_stats())

            def pixel():
                surface = viewer._picture.surface
                result = surface.grabFramebuffer() if real else surface.grab().toImage()
                return result.pixelColor(result.width()//2, result.height()//2).getRgb()

            self.assertEqual(pixel(), (0, 255, 255, 255))
            for i, matrix in enumerate(("bt601", "bt709", "bt2020")):
                frame = NV12(640, 360, bytes([120])*644*360, bytes([80, 200])*322*180,
                             644, 644, i != 1, matrix)
                viewer.set_frame(frame, frame_id=i+2)
                QTest.qWait(65 if real else 25)
                expected = frame.to_image().pixelColor(42, 42).getRgb()
                self.assertLessEqual(max(abs(a-b) for a, b in zip(expected, pixel())), 2)
                self.assertEqual(viewer.displayed_frame.frame_id, i+2)
            viewer.set_view(zoom=2)
            viewer.resize(704, 432)
            QTest.qWait(100 if real else 25)
            if real:
                self.assertEqual(viewer.render_stats()["uploads"], 4)
                print(viewer.render_stats())
                viewer._picture.surface.failed.emit("test.reset")
                QTest.qWait(100)
                self.assertEqual(viewer.render_stats()["reason"], "test.reset")
                self.assertEqual(viewer.render_stats()["backend"], "raster")
            self.assertEqual(viewer.map_to_source((352, 216)).pixel, (320, 180))
        finally:
            viewer.close()
            viewer.deleteLater()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)


if __name__ == "__main__":
    unittest.main(verbosity=2)
