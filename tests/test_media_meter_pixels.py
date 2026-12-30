# -*- coding: utf-8 -*-
"""分段表头的分组与峰值阈值，逐段校对软件和真实 Canvas 的像素。"""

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
from InstructionX_UIKit import T
from InstructionX_UIKit.components import AudioLevelMeter
from InstructionX_UIKit.media import Channel, ChannelLayout, MeterBlock


class MeterPixels(unittest.TestCase):
    def test_thresholds(self):
        m = AudioLevelMeter(clock=lambda: 1.)
        self.addCleanup(m.close)
        m.set_channels(ChannelLayout(1, tuple(Channel(i,str(i)) for i in range(12))))
        m.resize(1168, 670)
        m.show()
        view = m.viewport()
        levels = (-74, -52, -42, -21, -13, -12, -7, -4, -3, -1, 0, 1)
        peaks = tuple(10**(d/20) for d in levels)
        self.assertTrue(m.push_levels(MeterBlock(1, 0, 800, peaks, tuple(.5*x*x*800 for x in peaks),
                                                   tuple(d >= 0 for d in levels))))
        m.refresh()
        until(lambda: len(view.hits)==12 and view.hits[0][2] >= 0)
        actual = APP.platformName() not in ("offscreen", "minimal")
        if actual:
            self.assertEqual(view.render_stats()["backend"], "canvas", view.render_stats())
            image = view._canvas.grabFramebuffer()
        else:
            image = view.grab().toImage()
        self.assertFalse(image.isNull())
        sx, sy = image.width()/view.width(), image.height()/view.height()
        top, bottom = 38, view.height()-58
        def y(db):
            return bottom-(min(0, max(-60, db))+60)*(bottom-top)/60
        detected = set()
        for r, channel, peak in view.hits:
            x = int(sx*r.center().x())
            for pos in range(bottom-2, top-1, -4):
                if abs(peak-pos) < 4:
                    continue
                key = ("border.strong" if pos < y(levels[channel]) else
                       "danger" if pos <= y(-3) else "warning" if pos <= y(-12) else "success")
                detected.add(key)
                c = QColor(T("color."+key))
                rgb = image.pixelColor(x, int(sy*pos)).getRgb()
                delta = max(abs(a-b) for a,b in zip(rgb, c.getRgb()))
                self.assertLessEqual(delta, 14, (channel, pos, key, rgb, c))
        self.assertEqual(detected, {"border.strong", "danger", "warning", "success"})
        self.assertIsNotNone(m.reading(11).last_clip)



if __name__ == "__main__":
    unittest.main(verbosity=2)
