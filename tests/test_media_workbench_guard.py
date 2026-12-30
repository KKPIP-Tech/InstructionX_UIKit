# -*- coding: utf-8 -*-
"""工作台切源、换帧和重置操作在宿主侧等待新建路径确认。"""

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
from _media_wait import until


class Guard(unittest.TestCase):
    def setUp(self):
        self.w = w = lessons()["media_workbench"].window()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(1280, 912)
        w.show()
        w.tools.setCurrentIndex(2)
        QTest.qWait(130)
        self.start = (300, 400)
        self.click(self.start)
        self.click((2610, 400))
        self.draft = w.video.mask_draft()
        self.assertEqual(len(self.draft.nodes), 2)

    def click(self, point):
        v = self.w.video
        until(lambda: v.map_from_source(point) is not None, 10)
        pos = QPoint(*map(round, v.map_from_source(point)))
        QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=pos)

    def test_switches(self):
        w = self.w
        for change in (w.reset_project, w.undo_edit, w.redo_edit, w.review, w.split,
                       lambda: w.tools.setCurrentIndex(0), lambda: w.tools.setCurrentIndex(7),
                       lambda: w.timeline.request_seek(702), lambda: w.transport.request("step", 1),
                       lambda: w.transport.request("play"), lambda: w.activate("C1")):
            change()
            QTest.qWait(16)
            self.assertEqual(w.video.mask_draft(), self.draft, change)
            self.assertEqual(w.project.state.frame, 480)
            self.assertEqual(w.tools.currentIndex(), 2)
            self.assertEqual(w.timeline.position(), 480)
            self.assertFalse(w._alarm.isActive())
            self.assertEqual(w.mode.current(), 0)
            self.assertEqual(len(w.project.past), 0)
        self.assertIn("取消", w.fit.text())
        w.fit.click()
        self.assertIsNone(w.video.mask_draft())
        self.assertEqual(len(w.video.masks()), 1)
        w.timeline.request_seek(702)
        self.assertEqual(w.project.state.frame, 702)

    def test_finish(self):
        w = self.w
        w.activate("C1")
        self.click((1470, 1820))
        self.click(self.start)
        self.assertTrue(w.video.mask_draft().closed)
        w.apply_path.click()
        self.assertIsNone(w.video.mask_draft())
        self.assertEqual(len(w.video.masks()), 2)
        self.assertEqual(len(w.project.past), 1)
        self.assertEqual(w.video.tool, "mask")
        w.undo.click()
        self.assertEqual(len(w.video.masks()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
