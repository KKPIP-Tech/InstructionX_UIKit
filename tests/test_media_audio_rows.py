# -*- coding: utf-8 -*-
"""音频表头和路由输入在英文触控档保持可读且互不遮挡。"""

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

from PySide6.QtWidgets import QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QWidget
from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.media._rows import ToolRow
from demo.manual.examples import lessons


class Reflow(unittest.TestCase):
    def exercise(self, name):
        w = lessons()[name].window()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        density = DensityManager(w)
        try:
            w.show()
            w.resize(1120, 760)
            QTest.qWait(55)
            set_language("en")
            density.apply("touch")
            w.resize(480, 486)
            QTest.qWait(100)
            APP.processEvents()
            self.assertTrue(w.findChildren(ToolRow))
            for r in w.findChildren(ToolRow):
                if not r.isVisible():
                    continue
                controls = r.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                for c in controls:
                    if not c.isVisible() or c.isWindow():
                        continue
                    self.assertTrue(r.rect().contains(c.geometry()), (c, c.geometry(), r.rect()))
                    if isinstance(c, QAbstractButton):
                        self.assertGreaterEqual(c.width()+1, c.sizeHint().width(), c.text())
            fields = []
            for c in w.findChildren(QWidget):
                if not isinstance(c, (QComboBox, QLineEdit, QAbstractSpinBox)) or not c.isVisible():
                    continue
                if isinstance(c.parentWidget(), (QAbstractSpinBox, QComboBox)):
                    continue
                self.assertTrue(c.parent().rect().contains(c.geometry()), c)
                for f in fields:
                    if c.parent() is f.parent():
                        self.assertFalse(c.geometry().intersects(f.geometry()), (c, f))
                fields.append(c)
            density.apply("compact")
            w.resize(1280, 920)
            QTest.qWait(60)
            self.assertTrue(w.isVisible())
        finally:
            w.close()
            w.deleteLater()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
            set_language("zh")

    def test_channel_matrix(self):
        self.exercise("channel_matrix")

    def test_audio_level_meter(self):
        self.exercise("audio_level_meter")

    def test_loudness_history(self):
        self.exercise("loudness_history")

    def test_spectrum_analyzer(self):
        self.exercise("spectrum_analyzer")


if __name__ == "__main__":
    unittest.main(verbosity=2)
