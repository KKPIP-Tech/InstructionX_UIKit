# -*- coding: utf-8 -*-
"""检查导出表单、声场和转场在触控档的输入区域与任务操作。"""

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
            if name == "effect_browser":
                self.assertTrue(w._details.isVisible())
                w._details.click()
                QTest.qWait(45)
                self.assertTrue(w._detail.isVisible())
                self.assertTrue(w._try.isVisible())
                self.assertGreaterEqual(w._try.width()+1, w._try.sizeHint().width())
                w._details.click()
            elif name == "export_panel":
                jobs = w.panel._jobs
                self.assertTrue(jobs.picker.isVisible())
                self.assertGreaterEqual(jobs.picker.width(),
                                        jobs.picker.fontMetrics().horizontalAdvance(jobs.picker.currentText()) + 40)
                self.assertGreaterEqual(w.panel._form.height(), w.panel._form.minimumSizeHint().height())
            else:
                self.assertTrue(w.viewport().isVisible())
                self.assertTrue(w.rect().contains(w.viewport().geometry()))
                self.assertGreaterEqual(w._panel.y(), w.viewport().geometry().bottom())
            density.apply("compact")
            w.resize(1280, 920)
            QTest.qWait(60)
            self.assertTrue(w.isVisible())
        finally:
            w.close()
            w.deleteLater()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
            set_language("zh")

    def test_export_panel(self):
        self.exercise("export_panel")

    def test_effect_browser(self):
        self.exercise("effect_browser")

    def test_spatial_audio_panner(self):
        self.exercise("spatial_audio_panner")


if __name__ == "__main__":
    unittest.main(verbosity=2)
