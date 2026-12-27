# -*- coding: utf-8 -*-
"""尚未分配宽度的隐藏页不会按占位尺寸提前换行。"""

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

from PySide6.QtWidgets import QVBoxLayout, QWidget
from InstructionX_UIKit.components import Button
from InstructionX_UIKit.media._rows import ToolRow
from demo.manual.examples import lessons


class HiddenRows(unittest.TestCase):
    def test_workbench(self):
        win = lessons()["media_workbench"].window()
        self.addCleanup(win.close)
        win.setAttribute(Qt.WA_ShowWithoutActivating)
        win.resize(1340, 810)
        win.show()
        QTest.qWait(90)
        for mode in (1, 0, 2, 1, 0):
            win.mode.set_current(mode)
            QTest.qWait(55)
            self.assertEqual(win.height(), 810, mode)

    def test_panel(self):
        win = QWidget()
        self.addCleanup(win.close)
        col = QVBoxLayout(win)
        row = ToolRow(win)
        row.hide()
        col.addWidget(row)
        buttons = [Button("测试操作", parent=row) for _ in range(7)]
        for button in buttons:
            row.addWidget(button)
        win.setAttribute(Qt.WA_ShowWithoutActivating)
        win.resize(1040, 90)
        win.show()
        QTest.qWait(45)
        row.show()
        QTest.qWait(45)
        self.assertEqual(win.height(), 90)
        self.assertEqual(len({c.y() for c in buttons}), 1)
        win.resize(310, 150)
        QTest.qWait(60)
        self.assertGreater(len({c.y() for c in buttons}), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
