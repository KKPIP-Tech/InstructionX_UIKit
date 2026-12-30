# -*- coding: utf-8 -*-
"""组合示例随帧字幕、安全框和空白时段应与所见帧严格相符。"""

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
from demo.media_workbench import MediaWorkbench


class Subtitles(unittest.TestCase):
    def test_playhead(self):
        w = MediaWorkbench()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.resize(1400, 929)
        w.show()
        v = w.video
        until(v._ready, 12)
        real = APP.platformName() not in ("offscreen", "minimal")

        def frame():
            APP.processEvents()
            if real:
                self.assertEqual(v.render_stats()["backend"], "rhi", v.render_stats())
                return v._picture.surface.grabFramebuffer().copy()
            return v.grab().toImage()

        self.assertIn("风从海面", w.caption(v._shown))
        with_caption = frame()
        w.captions_visible.click()
        self.assertFalse(w.caption(v._shown))
        clean = frame()
        self.assertNotEqual(with_caption, clean)
        w.safe.click()
        self.assertNotEqual(clean, frame())
        w.safe.click()
        self.assertEqual(clean, frame())
        w.captions_visible.click()
        self.assertEqual(with_caption, frame())
        for i, active in [(44, False), (45, True), (198, True), (199, False), (300, True), (542, False)]:
            w.timeline.request_seek(i)
            until(lambda: v._ready() and v.displayed_frame.frame_id == i, 7)
            self.assertEqual(bool(w.caption(v._shown)), active)
            self.assertEqual(w.overlay_area(v._shown).isEmpty(), not active)
            if real:
                self.assertEqual("layerPixels" in v._picture.surface.resources.objects, active)


if __name__ == "__main__":
    unittest.main(verbosity=2)
