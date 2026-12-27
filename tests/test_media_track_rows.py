# -*- coding: utf-8 -*-
"""时间线紧凑布局仍独立操作各编辑策略。"""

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


class Tracks(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.w = lessons()["media_timeline"].window()
        self.w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.w.show()
        self.density = DensityManager(self.w)
        self.density.apply("touch")
        self.t = self.w.timeline
        self.a = self.t._tools
        self.w.resize(480, 620)
        QTest.qWait(100)

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        set_language("zh")

    def test_controls(self):
        a = self.a
        self.assertLessEqual(self.t.width(), 500)
        for w in (*a.checks.values(), a._mark, a._review, a._cancel, a._apply,
                  self.t._locate, self.t._clear, self.t._units_view):
            self.assertTrue(w.isVisible())
            self.assertGreaterEqual(w.width()+1, w.sizeHint().width(), w)
            self.assertTrue(w.parent().rect().contains(w.geometry()), w)
        for w in (a._action, a._remove):
            self.assertGreaterEqual(w.width(), w.fontMetrics().horizontalAdvance(w.currentText())+42)
        self.assertGreater(a._mark.y(), a.checks["magnetic"].y())
        self.assertGreaterEqual(self.t.viewport().height(), 112)

    def test_policy(self):
        a = self.a
        changes = []
        self.t.policy_changed.connect(changes.append)
        for key in ("snap", "magnetic", "follow", "links"):
            QTest.mouseClick(a.checks[key], Qt.LeftButton, pos=QPoint(10, 20))
            self.assertFalse(a.checks[key].isChecked())
        self.assertEqual(len(changes), 4)
        self.assertTrue(changes[0].magnetic and changes[0].follow and not changes[0].snap)
        self.assertTrue(changes[1].follow and not changes[1].magnetic)
        self.assertFalse(changes[2].follow)
        self.assertEqual(changes[2], changes[3])
        self.w.resize(1340, 720)
        QTest.qWait(60)
        self.assertEqual(len(changes), 4)
        self.assertFalse(a.links)
        self.assertEqual(a._mark.y(), a.checks["magnetic"].y())


if __name__ == "__main__":
    unittest.main(verbosity=2)
