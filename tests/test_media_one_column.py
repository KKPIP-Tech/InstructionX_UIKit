# -*- coding: utf-8 -*-
"""从宽面板一次收至单栏时，实际占用、详情切换、草稿和输入焦点必须保持正确。"""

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
from PySide6.QtWidgets import QBoxLayout, QVBoxLayout, QWidget
from demo.manual.examples import lessons


class OneColumn(unittest.TestCase):
    def exercise(self, name, embedded):
        set_language("en")
        self.addCleanup(set_language, "zh")
        v = lessons()[name].window()
        root = v
        if embedded:
            root = QWidget()
            layout = QVBoxLayout(root)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(v)
        root.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(self.dispose, root)
        density = DensityManager(root)
        self.assertGreaterEqual(v.sizeHint().width(), v._body.sizeHint().width())
        root.resize(1200, 870)
        root.show()
        QTest.qWait(85)
        effect = name == "effect_browser"
        field = v._query if effect else v._polar[1]
        field.setFocus()
        if effect:
            field.setText("A")
        else:
            field.setValue(33)
        for lang, mode in (("en", "standard"), ("zh", "compact"), ("en", "touch")):
            set_language(lang)
            density.apply(mode)
            root.resize(1092, 846)
            QTest.qWait(75)
            self.assertEqual(v._body.direction(), QBoxLayout.LeftToRight)
            if effect:
                self.assertTrue(v._detail.isVisible())
                field.setText("A")
            else:
                field.setValue(33)
            field.setFocus()
            root.resize(480, 846)
            QTest.qWait(75)
            self.assertEqual(root.width(), 480)
            self.assertEqual(v.width(), 480)
            self.assertIs(root.focusWidget(), field)
            if effect:
                self.assertFalse(v._detail.isVisible())
                self.assertEqual(field.text(), "A")
                v._details.click()
                QTest.qWait(40)
                self.assertEqual(root.width(), 480)
                self.assertTrue(v._detail.isVisible())
                self.assertFalse(v._gallery.isVisible())
                v._details.click()
            else:
                self.assertEqual(v._body.direction(), QBoxLayout.TopToBottom)
                self.assertEqual(field.value(), 33)
                self.assertGreater(v._wheels.y(), v._viewer.geometry().bottom())
                self.assertTrue(v._curve.parentWidget().rect().contains(v._curve.geometry()))

    @staticmethod
    def dispose(root):
        root.close()
        root.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_color(self):
        self.exercise("color_inspector", False)

    def test_effects(self):
        self.exercise("effect_browser", False)

    def test_embedded_color(self):
        self.exercise("color_inspector", True)

    def test_embedded_effects(self):
        self.exercise("effect_browser", True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
