# -*- coding: utf-8 -*-
"""窄屏触控下检查字幕联动、校对模式和调色参数命中区域。"""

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
from demo.manual.examples import lessons


class InspectorRows(unittest.TestCase):
    def window(self, name):
        set_language("en")
        self.w = w = lessons()[name].window()
        self.density = DensityManager(w)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        self.density.apply("touch")
        w.resize(480, 510)
        QTest.qWait(90)
        return w

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        set_language("zh")

    def check_group(self, *widgets):
        for i, c in enumerate(widgets):
            self.assertTrue(c.isVisible(), c)
            self.assertTrue(c.parent().rect().contains(c.geometry()), c)
            self.assertGreaterEqual(c.height(), 44)
            for other in widgets[i+1:]:
                a, b = c.mapTo(self.w, QPoint()), other.mapTo(self.w, QPoint())
                self.assertFalse(c.rect().translated(a).intersects(other.rect().translated(b)), (c, other))

    def test_captions(self):
        w = self.window("caption_editor")
        w.set_locale("简体中文", second="English", linked=True)
        for review in (True, False):
            w.set_review_mode(review)
            QTest.qWait(65)
            self.check_group(w._locale, w._switch, w._pair, w._link, w._buttons["cueBatch"],
                             w._start, w._end, w._body, w._picture, w._lane)
            for c in (w._link, w._pair, w._switch, w._buttons["cueBatch"]):
                self.assertGreaterEqual(c.width()+1, c.sizeHint().width())
            self.assertEqual(w.languages(), ("简体中文", "English"))
            self.assertTrue(w._link.isChecked())

    def test_grading(self):
        w = self.window("color_inspector")
        self.check_group(w.viewer(), w._picker, w._hold, w._on, w._modes, *w._numbers.values(),
                         *w._sliders.values(), w._bands, w._wheels, *w._polar, w._points,
                         w._add, w._remove, *w._coords, w._curve, w.scopes)
        self.assertGreaterEqual(w._picker.width(), w._picker.fontMetrics().horizontalAdvance(
            w._picker.currentText()) + 44)
        w.resize(1140, 800)
        QTest.qWait(45)
        self.assertLess(w._numbers["contrast"].x(), w._wheels.x())
        self.check_group(w._wheels, *w._numbers.values(), *w._coords, w._points)


if __name__ == "__main__":
    unittest.main(verbosity=2)
