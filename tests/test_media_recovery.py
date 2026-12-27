# -*- coding: utf-8 -*-
"""检视器回退、重建与晚到通知。实窗路径核对回读的帧像素。"""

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


from shiboken6 import isValid
from _media_wait import until
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaMask, MediaFrame, NV12

NATIVE = APP.platformName() not in ("minimal", "minimalegl", "offscreen")


class Recover(unittest.TestCase):
    def create(self, **kwargs):
        viewer = VideoViewer(**kwargs)
        viewer.setAttribute(Qt.WA_ShowWithoutActivating)
        viewer.resize(772, 540)
        self.addCleanup(lambda: isValid(viewer) and viewer.close())
        image = QImage(320, 180, QImage.Format_RGBA8888)
        image.fill(Qt.darkGreen)
        viewer.set_frame(image, frame_id=37)
        viewer.show()
        until(viewer._ready)
        return viewer

    def test_no_promotion(self):
        for mode in (("raster",) if NATIVE else ("raster", "auto", "rhi")):
            v = self.create(backend=mode)
            self.assertFalse(v.retry_backend())
            self.assertIsNone(v._retry)
            self.assertFalse(v.render_stats()["retrying"])
            self.assertEqual(v.render_stats()["backend"], "raster")

    def test_viewport_survives(self):
        w = self.create()
        pos = w.viewport()
        if not NATIVE:
            self.assertFalse(w.retry_backend())
            self.assertIs(w.viewport(), pos)
            return
        events = []
        w.backend_changed.connect(events.append)
        w.set_view(zoom=1.2)
        w.set_masks([MediaMask.shape("ellipse", (20, 40), (300, 120))], revision=4)
        until(w._ready)
        frame = NV12(320, 180, bytes([120])*320*180, bytes([110, 215])*160*90)
        inbox = w.open_inbox("camera", epoch=2)
        self.assertTrue(inbox.push(MediaFrame(frame, "camera", 38, epoch=2)))
        until(lambda: w._ready() and w.displayed_frame.frame_id == 38)
        w.set_masks([MediaMask.shape("rectangle", (10, 20), (300, 160))], revision=4)
        for i in range(3):
            self.assertEqual(w.render_stats()["backend"], "rhi")
            self.assertFalse(w.retry_backend())
            old = w._picture.surface
            old.failed.emit("unit.texture")
            old.failed.emit("unit.old")
            until(lambda: w.render_stats()["backend"] == "raster" and w._ready())
            self.assertTrue(w._retry.isVisible())
            self.assertEqual(w.render_stats()["reason"], "unit.texture")
            if i == 0:
                w._retry.click()
            else:
                self.assertTrue(w.retry_backend())
            until(lambda: w._ready() and not w.render_stats()["retrying"])
            self.assertEqual(events, ["raster", "rhi"]*(i+1))
            self.assertTrue(w._retry.isHidden())
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
            self.assertFalse(isValid(old))
            self.assertEqual(w.render_stats()["reason"], "")
            self.assertIs(w.viewport(), pos)
            self.assertEqual(w.view.zoom, 1.2)
            self.assertEqual(len(w.masks()), 1)
            self.assertFalse(inbox.stats()["closed"])
            center = pos.rect().toRectF().center()
            self.assertEqual(w.map_to_source(center).pixel, (160, 90))
            image = w._picture.surface.grabFramebuffer()
            self.assertFalse(image.isNull())
            value = image.pixelColor(image.width()//2, image.height()//2).getRgb()
            expected = frame.to_image().pixelColor(160, 90).getRgb()
            self.assertLessEqual(max(abs(a-b) for a,b in zip(value, expected)), 2)

    def test_close_before_fallback(self):
        w = self.create()
        if NATIVE:
            w._picture.surface.failed.emit("unit.close")
        w.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        APP.processEvents()
        self.assertFalse(isValid(w))


if __name__ == "__main__":
    unittest.main(verbosity=2)
