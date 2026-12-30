# -*- coding: utf-8 -*-
"""同一宿主在片段时间和项目时间间同步属性、关键帧与呈现帧。"""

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
from demo.manual.examples import lessons


class PropertyFlow(unittest.TestCase):
    def test_m16_4_opacity(self):
        w = lessons()["clip_inspector"].window()
        self.addCleanup(w.close)
        w.resize(960, 860)
        w.show()
        w.selected.set_current(0)
        w.inspector.select_parameter("opacity", notify=True)
        w.toggle.setChecked(True)
        w.playhead.setValue(45)
        until(lambda: w.video.displayed_frame and w.video.displayed_frame.frame_id == 285)
        before = w.video.displayed_frame.image
        self.assertEqual(w.inspector.values_for("opacity"), (65,))
        self.assertEqual(w.keys.selected_keys(), ("fade",))
        self.assertEqual(w.keys.curve().sample(45), 65)
        self.assertEqual(w.keys.curve().project_at(45), 285)
        w.move.click()
        until(lambda: w.video.displayed_frame and w.video.displayed_frame.frame_id == 465)
        self.assertEqual(w.inspector.values_for("opacity"), (65,))
        self.assertEqual(w.keys.curve().project_at(45), 465)
        self.assertEqual(w.video.displayed_frame.image, before)
        w.keys.select_keys(("full",), notify=True)
        until(lambda: w.video.displayed_frame.frame_id == 585)
        self.assertNotEqual(w.video.displayed_frame.image, before)
        self.assertEqual(w.playhead.value(), 165)
        self.assertEqual(w.inspector.values_for("opacity"), (100,))

    def test_m20_2_and_4(self):
        w = lessons()["clip_inspector"].window()
        self.addCleanup(w.close)
        w.resize(960, 860)
        w.show()
        p = w.inspector
        p.request_parameter("scale", 5, mode="delta")
        p.request_parameter("scale", 90, mode="absolute")
        self.assertEqual(p.values_for("scale"), (90, 90))
        w.back.click()
        self.assertEqual(p.values_for("scale"), (85, 115))
        w.selected.set_current(0)
        submitted = []
        p.key_requested.connect(submitted.append)
        p._key.click()
        self.assertEqual(len(submitted), 1)
        self.assertTrue(w.keys.isVisible())
        curve = w.keys.curve()
        key, = curve.keys
        self.assertEqual(w.keys.selected_keys(), (key.id,))
        self.assertEqual(key.frame, 240)
        self.assertEqual(curve.project_at(key.frame), 480)
        self.assertEqual(key.value, 85)
        w.keys._value.setText("120")
        w.keys._buttons["apply"].click()
        self.assertEqual(p.values_for("scale"), (120,))
        self.assertAlmostEqual(w.video.view.transform[0], 1.2)
        self.assertEqual(len(submitted), 1)
        w.back.click()
        self.assertEqual(p.values_for("scale"), (85,))
        self.assertEqual(w.keys.selected_keys(), (key.id,))
        self.assertAlmostEqual(w.video.view.transform[0], .85)


if __name__ == "__main__":
    unittest.main(verbosity=2)
