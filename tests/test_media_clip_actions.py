# -*- coding: utf-8 -*-
"""属性示例窄面板先选镜头再操作项目帧和曲线。"""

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

from demo.manual.examples import lessons
from InstructionX_UIKit.density import DensityManager


class ClipActions(unittest.TestCase):
    def test_touch(self):
        win = lessons()["clip_inspector"].window()
        self.addCleanup(win.close)
        win.setAttribute(Qt.WA_ShowWithoutActivating)
        win.show()
        density = DensityManager(win)
        density.apply("touch")
        win.resize(480, 840)
        QTest.qWait(90)
        self.assertEqual(win.width(), 480)
        self.assertGreater(win.move.y(), win.selected.geometry().bottom())
        for w in (win.selected, win.move, win.toggle, win.back):
            self.assertGreaterEqual(w.width()+1, w.sizeHint().width(), w)
        win.toggle.click()
        win.move.click()
        QTest.qWait(60)
        self.assertTrue(win.keys.isVisible())
        self.assertEqual(win.origin, 420)
        self.assertEqual(win.ids, ("A", "B"))
        win.resize(976, 980)
        QTest.qWait(60)
        self.assertEqual(win.move.y(), win.selected.y())
        self.assertEqual(win.origin, 420)


if __name__ == "__main__":
    unittest.main(verbosity=2)
