# -*- coding: utf-8 -*-
"""片段属性、批量编辑和回执隔离。"""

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

from InstructionX_UIKit.components import ClipInspector
from InstructionX_UIKit.media import ClipParameter, MediaMapping, MediaFrame, MediaView


class InspectorTests(unittest.TestCase):
    def setUp(self):
        self.panel = p = ClipInspector()
        self.data = {"7": {"scale": 80}, "8": {"scale": 110}}
        p.set_schema([ClipParameter("scale", "比例", 1, 200, animatable=True)])
        p.set_selection(["7", "8"])
        p.set_values(self.data, revision=4)
        self.requests = []
        p.parameter_requested.connect(self.requests.append)
        p.key_requested.connect(self.requests.append)

    def tearDown(self):
        self.panel.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_m20_1(self):
        f = MediaFrame(QImage(480, 270, QImage.Format_RGBA8888), source_size=(3840, 2160))
        m = MediaMapping(f, (464, 261), MediaView(transform=(1, 0, 0, 1, 96, -54)))
        x, y = m.project(1920, 1080)
        self.assertAlmostEqual(x-232, 11.6)
        self.assertAlmostEqual(y-130.5, -6.525)

    def test_m20_2(self):
        p = self.panel
        self.assertTrue(p.request_parameter("scale", 5, mode="delta"))
        e = self.requests[-1]
        self.assertEqual(e.after, (85, 115))
        self.assertEqual(p.values_for("scale"), (80, 110))
        self.assertFalse(p.request_parameter("scale", 90))
        p.set_values({"7": {"scale": 85}, "8": {"scale": 115}}, revision=5, operation_id=e.operation_id)
        self.assertTrue(p.request_parameter("scale", 90))
        self.assertEqual(self.requests[-1].before, (85, 115))
        self.assertEqual(self.requests[-1].after, (90, 90))
        self.assertTrue(p.reject_edit(self.requests[-1].operation_id, "撤销"))
        self.assertEqual(p.values_for("scale"), (85, 115))

    def test_m20_3(self):
        p = self.panel
        p.set_selection(["7"])
        p.request_parameter("scale", 120)
        p.set_selection(["8"])
        self.assertFalse(p.set_values({}, revision=5, operation_id=self.requests[0].operation_id))
        self.assertEqual(p.values_for("scale"), (110,))
        p.set_values(self.data, revision=5, locked=["8"])
        self.assertFalse(p.request_parameter("scale", 76))

    def test_m20_4(self):
        p = self.panel
        p.set_key_context(time=480-240, ambiguous=True)
        self.assertFalse(p.request_key("scale"))
        p.set_key_context(time=480-240)
        self.assertTrue(p.request_key("scale"))
        e = self.requests[0]
        self.assertEqual(e.context["time"], 240)
        p.set_values(self.data, revision=5, operation_id=e.operation_id)
        self.assertEqual(len(self.requests), 1)

    def test_example(self):
        from demo.manual.examples import lessons
        example = lessons()["clip_inspector"].window()
        example.show()
        QTest.qWait(30)
        example.inspector.request_parameter("scale", 5, mode="delta")
        self.assertEqual(example.inspector.values_for("scale"), (85, 115))
        example.back.click()
        self.assertEqual(example.inspector.values_for("scale"), (80, 110))
        example.close()
        example.deleteLater()


if __name__ == "__main__":
    unittest.main(verbosity=2)
