# -*- coding: utf-8 -*-
"""同一画面上的原片、草稿与已确认版本不能串用统计。"""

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

from dataclasses import replace
import numpy as np

from InstructionX_UIKit.components import ColorInspector, VideoScopes
from InstructionX_UIKit.media import (
    AnalysisKey, ColorContext, GradeLayer, GradeStack, MediaFrame, ScopeFrame, SignalRange, TonePoint,
)


class Stage(unittest.TestCase):
    def setUp(self):
        self.panel = p = ColorInspector()
        self.addCleanup(p.close)
        self.scopes = s = VideoScopes(compact=True)
        self.addCleanup(s.close)
        self.context = ColorContext("RGB", "RGB", "RGB", "srgb", "srgb", version=3)
        p.set_color_context(self.context)
        self.base = GradeStack((GradeLayer("a"),), 16)
        p.set_grade(self.base)
        image = QImage(128, 72, QImage.Format_RGBA8888)
        image.fill(QColor(90, 90, 90))
        self.frame = MediaFrame(image, "source", 756)
        p.set_frame(self.frame)
        self.requests = []
        p.scope_requested.connect(self.requests.append)
        p.scope_requested.connect(s.set_target)
        self.target = AnalysisKey.for_frame(self.frame, SignalRange(8))
        self.assertTrue(p.set_scope_target(self.target))
        self.assertEqual(len(self.requests), 1)

    def sample(self):
        p = self.panel
        preview = replace(p.grade_preview(), split=0)
        image = preview.raster(self.frame.image)
        luma = np.frombuffer(image.constBits(), np.uint8).reshape(72, 128, 4)[..., 0]
        return ScopeFrame.from_planes(p.scope_target(), luma)

    def test_m23_4_same_frame(self):
        p, s = self.panel, self.scopes
        p.set_view_mode("compare")
        old = self.sample()
        self.assertTrue(p.set_scope_data(old))
        self.assertTrue(s.set_scope_frame(old))
        p.set_grade(GradeStack((GradeLayer("a", exposure_ev=1),), 17))
        self.assertFalse(p.set_scope_data(old))
        self.assertFalse(s.set_scope_frame(old))
        self.assertIn("16", s._info.text())
        result = self.sample()
        self.assertTrue(p.set_scope_data(result))
        self.assertTrue(s.set_scope_frame(result))
        self.assertEqual(result.key.identity, self.frame.identity)
        self.assertEqual(result.key.grade_version, 17)
        self.assertEqual(result.key.color_version, 3)
        self.assertIn("17", s._info.text())
        image = p.viewer()._grade.raster(self.frame.image)
        self.assertEqual(image.pixelColor(16, 36).red(), old.histogram.argmax())
        self.assertEqual(image.pixelColor(96, 36).red(), result.histogram.argmax())
        self.assertGreater(image.pixelColor(96, 36).red(), image.pixelColor(16, 36).red())

    def test_bypass_and_update(self):
        p = self.panel
        old = self.sample()
        p.set_view_mode("source")
        self.assertTrue(p.scope_target().bypass)
        self.assertFalse(p.set_scope_data(old))
        bypass = self.sample()
        p.set_view_mode("graded")
        self.assertFalse(p.scope_target().bypass)
        self.assertFalse(p.set_scope_data(bypass))
        self.assertTrue(p.set_scope_data(old))
        p.set_color_context(replace(self.context, version=4))
        self.assertFalse(p.set_scope_data(old))
        self.assertEqual(p.scope_target().color_version, 4)
        self.assertFalse(p.set_scope_target(replace(self.target, size=(640, 360))))
        p.set_scope_target(None)
        self.assertIsNone(p.scope_target())
        self.assertFalse(p.set_scope_data(old))

    def test_drafts_cancel_and_receipt(self):
        p = self.panel
        old = self.sample()
        slider = p._sliders["exposure_ev"]
        slider.setSliderDown(True)
        slider.setValue(50)
        one = self.sample()
        slider.setValue(100)
        second = self.sample()
        self.assertEqual((one.key.draft_version, second.key.draft_version), (1, 2))
        self.assertEqual(one.key.draft_id, second.key.draft_id)
        self.assertFalse(p.set_scope_data(one))
        self.assertFalse(p.set_scope_data(old))
        self.assertTrue(p.set_scope_data(second))
        p.cancel_edit()
        slider.setSliderDown(False)
        self.assertFalse(p.set_scope_data(second))
        self.assertTrue(p.set_scope_data(old))
        slider.setSliderDown(True)
        slider.setValue(50)
        self.assertNotEqual(one.key.draft_id, p.scope_target().draft_id)
        self.assertFalse(p.set_scope_data(one))
        requests = []
        p.grade_requested.connect(requests.append)
        slider.setSliderDown(False)
        self.assertEqual(len(requests), 1)
        self.assertTrue(p.set_grade(replace(requests[0].after, version=17), operation_id=requests[0].operation_id))
        self.assertEqual(p.scope_target().grade_version, 17)
        self.assertFalse(p.scope_target().draft_id)

    def test_m23_2_conflicting_tone(self):
        p = self.panel
        points = tuple(TonePoint(str(i), x, y) for i, (x, y) in
                       enumerate(((0, 0), (.5, .56), (.75, .8), (1, 1))))
        p.set_grade(GradeStack((GradeLayer("a", points=points),), 17))
        p._points.setCurrentIndex(2)
        p._points.activated.emit(2)
        p._coords[0].setValue(50)
        p._coords[0].editingFinished.emit()
        self.assertEqual(p.active_layer().points, points)
        self.assertIn("3", p._status.text())
        self.assertIn("0.5", p._status.text())
        self.assertEqual(p.active_layer().points[1].y, .56)
        self.assertFalse(p.commit_edit())


if __name__ == "__main__":
    unittest.main(verbosity=2)
