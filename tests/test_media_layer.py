# -*- coding: utf-8 -*-
"""播放头更新必须保留物理分辨率波形。数据、视窗、尺寸和主题变化使其失效。"""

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


import numpy as np
from _media_wait import until
from InstructionX_UIKit.components import AudioWaveform
from InstructionX_UIKit.media import PeakBlock


class CachedWave(unittest.TestCase):
    def test_peak_pixel_and_invalidation(self):
        v = AudioWaveform()
        self.addCleanup(v.close)
        self.addCleanup(ThemeManager.instance().set_mode, ThemeManager.instance().mode)
        v.resize(761, 413)
        v.set_source("a", sample_rate=48000, channels=("L", "R"), length=48000)
        data = np.zeros(48000)
        for key in ("L", "R"):
            self.assertTrue(v.put_peaks(key, PeakBlock(0, data)))
        area = v.viewport()
        real = APP.platformName() not in ("offscreen", "minimal")
        v.show()
        until(lambda: area.render_stats()["draws"] > 0)
        APP.processEvents()

        def image():
            if real:
                self.assertEqual(area.render_stats()["backend"], "canvas", area.render_stats())
                img = area._canvas.grabFramebuffer()
            else:
                img = area.grab().toImage()
            self.assertFalse(img.isNull())
            self.assertLessEqual(abs(img.width()-area.width()*area.devicePixelRatioF()), 1)
            return img.copy()

        def check_change(op, rebuild=True):
            old = image()
            stats = area.render_stats()
            op()
            until(lambda: area.render_stats()["draws"] > stats["draws"])
            new = image()
            self.assertNotEqual(old, new)
            if real:
                builds = area.render_stats()["layer_builds"]
                self.assertGreater(builds, 0)
                self.assertEqual(builds > stats["layer_builds"], rebuild)

        check_change(lambda: v.set_position(10564), False)
        check_change(lambda: v.set_position(11612), False)
        data[24000] = 1.
        check_change(lambda: v.put_peaks("R", PeakBlock(0, data)))
        self.assertEqual(max(col[2] for col in v._visible["R"]), 1.)
        check_change(lambda: v.set_window(12000, 34000))
        check_change(lambda: v.set_selection((13715, 19221)))
        check_change(lambda: v.resize(727, 353))
        check_change(ThemeManager.instance().toggle)
        check_change(lambda: v.set_position(18112), False)
        if real:
            stats = area.render_stats()
            self.assertLessEqual(stats["layer_bytes"], 4096*2304*4)
            self.assertGreater(stats["layer_bytes"], 0)



if __name__ == "__main__":
    unittest.main(verbosity=2)
