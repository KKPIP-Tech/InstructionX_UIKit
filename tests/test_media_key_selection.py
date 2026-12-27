# -*- coding: utf-8 -*-
"""曲线的外部选择、精确预览和手势身份。"""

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
from InstructionX_UIKit.components import KeyframeEditor
from InstructionX_UIKit.media import KeyCurve, Keyframe, ClipParameter


class KeySelection(unittest.TestCase):
    def test_controls(self):
        a = KeyCurve("C2", ClipParameter("scale", "缩放", 1, 300, unit="%"),
                     (Keyframe("k", 20, 100),))
        b = KeyCurve("C3", a.parameter, (Keyframe("k", 20, 89),))
        v = KeyframeEditor()
        self.addCleanup(v.close)
        v.resize(980, 460)
        v.set_curves((a, b), revision=5)
        v.set_window(0, 60)
        v.set_position(20)
        v.show()
        changes, preview, submitted, cancelled = [], [], [], []
        v.curve_changed.connect(lambda *event: changes.append(event))
        v.keys_previewed.connect(preview.append)
        v.keys_requested.connect(submitted.append)
        v.cancelled.connect(cancelled.append)
        self.assertTrue(v.select_curve("C3", "scale"))
        self.assertTrue(v.select_keys(["k"]))
        self.assertEqual(v.selected_keys(), ("k",))
        self.assertEqual(v.curve(), b)
        self.assertFalse(v.select_curve("C2", "missing"))
        self.assertFalse(changes)
        until(lambda: v.viewport().hint is not None)
        QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=v.viewport().hint.center().toPoint())
        self.assertTrue(v._time.hasSelectedText())
        v._value.selectAll()
        QTest.keyClicks(v._value, "125")
        until(lambda: bool(preview))
        self.assertEqual(preview[-1].after.sample(20), 125)
        self.assertEqual(v.curve().sample(20), 89)
        v._buttons["cancel"].click()
        self.assertEqual(cancelled[-1], preview[-1])
        self.assertFalse(submitted)
        v._value.selectAll()
        QTest.keyClicks(v._value, "555")
        v._buttons["apply"].click()
        self.assertIn("555", v._status.text())
        self.assertIn("300", v._status.text())
        self.assertFalse(submitted)
        v._value.selectAll()
        QTest.keyClicks(v._value, "95")
        until(lambda: preview[-1].after.sample(20)==95)
        v._buttons["apply"].click()
        edit, = submitted
        self.assertEqual(edit.operation_id, preview[-1].operation_id)
        v.set_curves((a, edit.after), revision=6, operation_id=edit.operation_id)
        self.assertEqual(v.selected_keys(), ("k",))
        v.select_curve("C2", "scale", notify=True)
        self.assertEqual(v.selected_keys(), ())
        self.assertEqual(changes, [("C2", "scale")])
        v.select_keys(("k",))
        v.set_curves((b,), revision=7)
        self.assertFalse(v.selected_keys())


if __name__ == "__main__":
    unittest.main(verbosity=2)
