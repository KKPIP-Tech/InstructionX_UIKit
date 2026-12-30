# -*- coding: utf-8 -*-
"""媒体工具行换行、翻译和编辑焦点回归。"""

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

from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.media._rows import ToolRow
from demo.manual.examples import lessons


class ToolRows(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.w = lessons()["keyframe_editor"].window()
        self.w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.density = DensityManager(self.w)
        self.w.show()
        self.density.apply("touch")
        self.resize(480)

    def resize(self, width):
        self.w.resize(width, 680)
        QTest.qWait(45)
        APP.processEvents()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        set_language("zh")

    def test_labels(self):
        w = self.w
        self.assertEqual(w.width(), 480)
        for button in (*w._buttons.values(), w._linked):
            self.assertGreaterEqual(button.width(), button.sizeHint().width() - 1, button.text())
            self.assertGreaterEqual(button.height(), 44)
        self.assertGreaterEqual(w._primary.width(),
                                w._primary.fontMetrics().horizontalAdvance(w._primary.currentText()) + 40)
        self.assertIn("Bézier", w._primary.itemData(w._primary.currentIndex(), Qt.ToolTipRole))
        self.assertGreater(w._buttons["cancel"].y(), w._time.y())
        self.assertEqual(len(w.findChildren(ToolRow)), 2)

    def test_resize_without_replacing_field(self):
        w = self.w
        field = w._time
        field.setFocus()
        field.setText("392")
        field.setCursorPosition(1)
        for width in (1260, 452, 936, 516, 1300):
            self.resize(width)
            self.assertIs(field, w.focusWidget())
            self.assertEqual((field.text(), field.cursorPosition()), ("392", 1))
        self.assertEqual(w._buttons["cancel"].y(), field.y())
        self.assertEqual(w._buttons["cancel"].parent().height(), 44)

    def test_hide_show_density(self):
        w = self.w
        w._linked.hide()
        self.resize(1040)
        self.density.apply("compact")
        set_language("zh")
        self.resize(480)
        self.assertTrue(w._linked.isHidden())
        w._linked.show()
        QTest.qWait(40)
        self.assertTrue(w._linked.isVisible())
        controls = (w._primary, w._value, w._time, w._linked, *w._buttons.values())
        for i, a in enumerate(controls):
            self.assertTrue(a.parent().rect().contains(a.geometry()))
            for b in controls[i+1:]:
                self.assertFalse(a.geometry().intersects(b.geometry()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
