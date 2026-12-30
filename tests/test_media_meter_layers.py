# -*- coding: utf-8 -*-
"""逐块更新峰值时保留刻度层，核对选择、窗口、声道和主题失效。"""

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
from InstructionX_UIKit.components import AudioLevelMeter
from InstructionX_UIKit.media import Channel, ChannelLayout, MeterBlock


class MeterLayers(unittest.TestCase):
    def setUp(self):
        self.v = v = AudioLevelMeter(clock=lambda: 1.)
        self.addCleanup(v.close)
        self.addCleanup(ThemeManager.instance().set_mode, ThemeManager.instance().mode)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.set_auto_refresh(False)
        v.resize(816, 528)
        self.channels = tuple(Channel(i, "A"+str(i)) for i in range(12))
        v.set_channels(ChannelLayout(1, self.channels))
        v.show()
        self.area = area = v.viewport()
        self.hw = APP.platformName() not in ("offscreen", "minimal")
        until(lambda: len(area.hits) == len(self.channels), 8)
        if self.hw:
            self.assertEqual(area.render_stats()["backend"], "canvas", area.render_stats())
            self.assertGreater(area.render_stats()["layer_builds"], 0)

    def image(self):
        if self.hw:
            return self.area._canvas.grabFramebuffer().copy()
        return self.area.grab().toImage()

    def check_change(self, change, rebuild=True):
        before = self.image()
        a = self.area
        stats = a.render_stats()
        change()
        until(lambda: a.render_stats()["draws"] > stats["draws"], 8)
        after = self.image()
        self.assertFalse(after.isNull())
        self.assertNotEqual(before, after)
        if self.hw:
            self.assertEqual(a.render_stats()["layer_builds"] > stats["layer_builds"], rebuild)

    def push(self, n, value):
        self.assertTrue(self.v.push_levels(MeterBlock(1, n*800, 800, (value,)*12,
                                                     (.5*value**2*800,)*12, (value>=1,)*12)))
        self.v.refresh()

    def test_moving_peaks(self):
        self.check_change(lambda: self.push(0, .01), False)
        self.check_change(lambda: self.push(1, 1.01), False)
        self.assertEqual(self.v.reading(11).last_clip, 1599)
        self.check_change(lambda: self.v.select_channel(9))
        self.check_change(lambda: self.v.set_scale(-36, 3))
        self.check_change(lambda: self.v.resize(785, 512))
        self.check_change(ThemeManager.instance().toggle)

    def test_channel_and_scroll(self):
        v, area = self.v, self.area
        self.check_change(lambda: v.set_channels(ChannelLayout(2, tuple(Channel(100+i, str(i)) for i in range(52)))))
        self.assertGreater(area.maximum, 0)
        self.assertEqual(area.hits[0][1], 100)
        def scroll():
            area.offset = area.maximum
            area.redraw()
        self.check_change(scroll)
        self.assertEqual(area.hits[-1][1], 151)
        self.assertGreater(area.hits[0][1], 100)
        self.check_change(lambda: v.set_channels(ChannelLayout(3, ())), False)
        self.assertEqual(area.hits, [])
        self.assertEqual((area.offset, area.maximum), (0, 0))
        self.check_change(lambda: v.set_channels(ChannelLayout(4, self.channels)))
        self.assertEqual([h[1] for h in area.hits], list(range(12)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
