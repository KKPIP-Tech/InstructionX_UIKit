# -*- coding: utf-8 -*-
"""调色手势、旁路捕获、LUT 与示波回执。"""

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
from InstructionX_UIKit.components import ColorInspector
from InstructionX_UIKit.media import (AnalysisKey, ColorContext, GradeLayer, GradeStack, LutPreset, MediaFrame,
                                     ScopeFrame, SignalRange)


class Inspector(unittest.TestCase):
    def setUp(self):
        w = self.w = ColorInspector()
        w.resize(956, 512)
        w.set_color_context(ColorContext("s", "s", "s", "srgb", "srgb", calibrated=True))
        self.grade = GradeStack((GradeLayer("g1", exposure_ev=1), GradeLayer("g2")), 16)
        w.set_grade(self.grade)
        image = QImage(64, 32, QImage.Format_RGBA8888)
        image.fill(Qt.green)
        self.frame = MediaFrame(image, "v", 756)
        w.set_frame(self.frame)
        self.edits = []
        w.grade_requested.connect(self.edits.append)
        self.addCleanup(w.close)
        w.show()
        QTest.qWait(70)

    def test_bypass_capture(self):
        w = self.w
        QTest.mousePress(w._hold, Qt.LeftButton)
        self.assertTrue(w.viewer()._grade.bypass)
        APP.sendEvent(w._hold, QEvent(QEvent.UngrabMouse))
        self.assertFalse(w.viewer()._grade.bypass)
        QTest.mouseRelease(w._hold, Qt.LeftButton)
        self.assertEqual(w.grade(), self.grade)
        self.assertFalse(self.edits)

    def test_drag_wheel_and_curve(self):
        w = self.w
        wheel = w._wheels
        center = wheel._areas()[1][1].center().toPoint()
        end = center+QPoint(114, 16)
        QTest.mousePress(wheel, Qt.LeftButton, pos=center)
        QTest.mouseMove(wheel, end)
        QTest.mouseRelease(wheel, Qt.LeftButton, pos=end)
        self.assertEqual(len(self.edits), 1)
        e = self.edits[0]
        self.assertAlmostEqual(e.after.layers[0].wheels[1].amount, 1)
        self.assertEqual(e.before.layers[1], e.after.layers[1])
        w.set_grade(replace(e.after, version=17), operation_id=e.operation_id)
        curve = w._curve
        QTest.mouseClick(curve, Qt.LeftButton, pos=curve.area().center().toPoint())
        self.assertEqual(len(self.edits), 2)
        self.assertEqual(len(self.edits[-1].after.layers[0].points), 3)
        self.assertTrue(w.reject_edit(self.edits[-1].operation_id, "已拒绝"))
        self.assertEqual(len(w.active_layer().points), 2)
        if APP.platformName() not in ("minimal", "offscreen"):
            self.assertEqual(wheel.render_stats()["backend"], "canvas")
            self.assertEqual(w.viewer().render_stats()["backend"], "rhi")

    def test_invalid_and_late_lut(self):
        w = self.w
        w.set_lut_presets((LutPreset("a", "甲", "s", "s", 3, 1), LutPreset("b", "乙", "s", "s", 4, 1)))
        first = w.request_lut("a")
        new = w.request_lut("b")
        self.assertFalse(w.set_lut(first, np.ones((3, 3))))
        self.assertTrue(w.set_lut(new, np.ones((4, 3))))
        e = self.edits[-1]
        w.set_grade(replace(e.after, version=17), operation_id=e.operation_id)
        prior = w.grade()
        self.assertFalse(w.set_lut(w.request_lut("a"), np.ones((2, 3))))
        self.assertEqual(w.grade(), prior)
        self.assertEqual(len(self.edits), 1)

    def test_versioned_scope(self):
        w = self.w
        a = AnalysisKey.for_frame(self.frame, SignalRange(8), grade_version=16)
        old = ScopeFrame.from_planes(a, np.zeros((32, 64), np.uint8))
        self.assertTrue(w.set_scope_target(a))
        self.assertTrue(w.set_scope_data(old))
        requests = []
        w.scope_requested.connect(requests.append)
        w.set_grade(replace(self.grade, version=17))
        self.assertEqual(requests[-1].grade_version, 17)
        self.assertFalse(w.set_scope_data(old))
        self.assertTrue(w.set_scope_data(replace(old, key=requests[-1])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
