# -*- coding: utf-8 -*-
"""静态坐标和实时信号分开更新。采样曲线与投影变更仍要影响当帧像素。"""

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
from InstructionX_UIKit.components import SpectrumAnalyzer, SpatialAudioPanner
from InstructionX_UIKit.media import ChannelLayout, Channel, SoundObject, SpectrumFormat


class AudioLayers(unittest.TestCase):
    def exercise(self, v, dynamic, change):
        v.resize(813, 415)
        self.addCleanup(v.close)
        v.show()
        area = v.viewport()
        until(lambda: area.render_stats()["draws"] > 0, 7)
        APP.processEvents()
        real = APP.platformName() not in ("offscreen", "minimal")

        def snap():
            if real:
                self.assertEqual(area.render_stats()["backend"], "canvas", area.render_stats())
                return area._canvas.grabFramebuffer().copy()
            return area.grab().toImage()

        for i, update in enumerate((dynamic, change)):
            first = snap()
            before = area.render_stats()
            update()
            until(lambda: area.render_stats()["draws"] > before["draws"], 7)
            result = snap()
            self.assertFalse(result.isNull())
            self.assertNotEqual(first, result)
            if real:
                count = area.render_stats()["layer_builds"]
                self.assertGreater(count, 0)
                self.assertEqual(count > before["layer_builds"], bool(i))

    def test_panner(self):
        v = SpatialAudioPanner()
        v.set_layout(ChannelLayout(1, (Channel(1, "L", "L", (-.5, .3, 0)),)))
        v.set_objects((SoundObject("a", (.2, .3, .7)),), 1)
        self.exercise(v, lambda: v.set_objects((SoundObject("a", (.45, .3, .1)),), 2),
                      lambda: v.set_projection("xz"))

    def test_spectrum(self):
        v = SpectrumAnalyzer()
        v.set_format(SpectrumFormat(1, 48000, 4096, "Hann", 800, reference=1, corrected=True))
        v.set_mode("overlay")
        v.push_bins(np.full(2049, .001), version=1, serial=0, sample=0)
        self.exercise(v, lambda: v.push_bins(np.full(2049, .6), version=1, serial=1, sample=800),
                      lambda: v.set_db_range(-48, 0))



if __name__ == "__main__":
    unittest.main(verbosity=2)
