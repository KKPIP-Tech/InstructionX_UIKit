# -*- coding: utf-8 -*-
"""素材、胶片和波形的触控工具行保留来源选择与时间范围。"""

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

from PySide6.QtWidgets import QAbstractButton
from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.media._rows import ToolRow
from demo.manual.examples import lessons


class RangeRows(unittest.TestCase):
    def exercise(self, page, key):
        set_language("en")
        w = lessons()[page].window()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        try:
            control = getattr(w, key) if key else w
            value = control.selection()
            w.show()
            density = DensityManager(w)
            density.apply("touch")
            w.resize(468, 650)
            QTest.qWait(100)
            self.assertLessEqual(w.width(), 480)
            for field in control._fields:
                self.assertGreaterEqual(field.width(), 82)
                self.assertGreaterEqual(field.height(), 44)
            for r in control.findChildren(ToolRow):
                self.assertTrue(r.isVisible())
                for button in r.findChildren(QAbstractButton, options=Qt.FindDirectChildrenOnly):
                    self.assertGreaterEqual(button.width()+1, button.sizeHint().width(), button.text())
            if page == "media_bin":
                for compact in (True, False):
                    control.set_compact(compact)
                    QTest.qWait(32)
                    self.assertEqual(control._fields[0].isVisible(), not compact)
                    self.assertTrue(control._view.isVisible())
            density.apply("standard")
            w.resize(1100, 690)
            QTest.qWait(40)
            self.assertEqual(value, control.selection())
        finally:
            w.close()
            w.deleteLater()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
            set_language("zh")

    def test_assets(self):
        self.exercise("media_bin", "panel")

    def test_film(self):
        self.exercise("filmstrip", "strip")

    def test_wave(self):
        self.exercise("audio_waveform", "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
