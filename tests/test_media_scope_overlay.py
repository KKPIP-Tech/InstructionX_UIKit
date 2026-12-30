# -*- coding: utf-8 -*-
"""视频 RGB 叠加、分量并排、迹线强度与调色数据隔离。"""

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
from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit.components import VideoScopes
from InstructionX_UIKit.media import AnalysisKey, SignalRange, ScopeFrame
from InstructionX_UIKit.media._scope_trace import Trace
from _media_wait import until


class Overlay(unittest.TestCase):
    def setUp(self):
        self.w = w = VideoScopes()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(900, 410)
        self.key = AnalysisKey(("shot", 0, 4, 32, 0), (320, 256), 0, 0, None, SignalRange(8, 0, 255))
        y = np.tile(np.arange(256, dtype=np.uint8)[:, None], (1, 320))
        rgb = np.stack((y, y, y), axis=2)
        rgb[:, 160:] = (255, 15, 101)
        self.frame = ScopeFrame.from_planes(self.key, y, rgb=rgb, columns=320)
        w.set_scope_frame(self.frame)
        self.events = []
        w.analysis_requested.connect(self.events.append)
        self.plot = w.viewport()
        w.show()
        until(lambda: bool(self.plot.plots))

    def mode(self, target):
        until(lambda: bool(self.plot.plots) and self.plot.plots[0][0] == target)
        return self.plot.plots[0][1]

    def test_additive_primaries_and_neutral(self):
        trace = Trace.project(self.frame.rgb, 256, 0, 255, 320, 256)
        image = trace.texture(1, overlay=True)
        self.assertEqual(image.width(), 320)
        self.assertEqual(image.pixelColor(10, 128).getRgb()[:3], (255, 255, 255))
        for i, k in enumerate((255, 15, 101)):
            actual = image.pixelColor(180, 255-k).getRgb()
            self.assertGreater(actual[i], 240)
            self.assertEqual(sum(actual[:3]), actual[i])
        self.assertEqual(image.pixelColor(180, 32).alpha(), 0)

    def test_probe_and_hold(self):
        v = self.w
        v.set_mode("rgb_overlay")
        v.set_hold(True)
        area = self.mode("scopeOverlay")
        pos = QPointF(area.left()+area.width()*.75, area.top()+area.height()*.5/256)
        APP.sendEvent(self.plot, QMouseEvent(QEvent.MouseMove, pos, self.plot.mapToGlobal(pos),
                                           Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        result = self.plot.probe
        self.assertEqual(result["counts"], (256, 0, 0))
        self.assertEqual(result["count"], 256)
        self.assertIn("RGB", result["domain"])
        self.assertEqual(v._tabs.current(), 2)
        v.set_mode("rgb")
        self.mode("scopeRGB")
        self.assertIsNone(self.plot.probe)
        self.assertTrue(v._hold.isChecked())
        self.assertIs(v.scope_frame(), self.frame)
        self.assertFalse(self.events)

    def test_popup_actions_and_translation(self):
        v = self.w
        v._settings.click()
        until(lambda: v._popup and v._popup.isVisible())
        self.assertFalse(v._settings.icon().isNull())
        self.assertTrue(v._slider.isVisible())
        self.assertEqual(v._slider.value(), 0)
        v._slider.setValue(10)
        self.assertEqual(v.trace_gain(), 2)
        self.assertIn("200%", v._gain_label.text())
        v._rgb_switch.set_current(1)
        self.mode("scopeOverlay")
        v._popup.hide()
        v.set_mode("luma")
        self.mode("scopeLuma")
        set_language("en", root=v)
        v._tabs.set_current(2)
        self.mode("scopeOverlay")
        v._settings.click()
        self.assertIn("Trace", v._gain_label.text())
        self.assertIn("overlay", v._rgb_switch.current_text())
        self.assertEqual(v._slider.value(), 10)
        v._reset_gain()
        self.assertEqual(v.trace_gain(), 1.)
        self.assertEqual(v._slider.value(), 0)
        v._rgb_switch.set_current(0)
        self.mode("scopeRGB")
        v.hide()
        self.assertFalse(v._popup.isVisible())
        self.assertFalse(self.events)

    def test_gain_no_seeking_or_changes_to_data(self):
        v = self.w
        v.set_hold(True)
        v.set_mode("rgb_overlay")
        self.mode("scopeOverlay")
        before = self.frame.rgb.copy()
        levels = []
        for gain in (.125, .5, 1, 2, 8):
            v.set_trace_gain(gain)
            until(lambda: self.plot.images["trace"][0][-1] == gain)
            image = self.plot.images["trace"][2]
            levels.append(image.pixelColor(30, 80).alpha())
        self.assertEqual(levels, sorted(set(levels)))
        np.testing.assert_array_equal(before, self.frame.rgb)
        self.assertIs(v.scope_frame(), self.frame)
        self.assertFalse(self.events)
        for bad in (0, -.5, 8.01, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                v.set_trace_gain(bad)
        self.assertEqual(v.trace_gain(), 8.)

    def test_compact_does_not_drop_overlay(self):
        v = self.w
        v.set_mode("rgb_overlay")
        v.set_compact(True)
        v.resize(248, 296)
        self.mode("scopeOverlay")
        self.assertEqual(v._menu.currentIndex(), 1)
        v._menu.activated.emit(0)
        self.mode("scopeLuma")
        v._menu.activated.emit(1)
        self.mode("scopeOverlay")
        self.assertEqual(v.width(), 248)


if __name__ == "__main__":
    unittest.main(verbosity=2)
