# -*- coding: utf-8 -*-
"""新建路径在切换工具前等待宿主明确提交或取消。"""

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


def click_point(v, point):
    until(lambda: v.map_from_source(point) is not None, 10)
    pos = QPoint(*map(round, v.map_from_source(point)))
    QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=pos)


class Drafts(unittest.TestCase):
    def setUp(self):
        self.w = w = lessons()["video_viewer"].window()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.v = w.viewer
        w.resize(1120, 820)
        w.show()
        w.tools.setCurrentIndex(2)
        QTest.qWait(80)
        self.start = (512, 500)
        click_point(self.v, self.start)
        click_point(self.v, (2320, 490))
        self.path = self.v.mask_draft()
        self.assertEqual(len(self.path.nodes), 2)

    def test_tool_change(self):
        v, w = self.v, self.w
        cancelled = []
        v.cancelled.connect(cancelled.append)
        self.assertTrue(v.set_tool("pen"))
        self.assertFalse(v.set_tool("crop"))
        self.assertFalse(v.set_pair(v.displayed_frame, v.displayed_frame))
        for command in (w.reset, w.undo_mask, lambda: w.tools.setCurrentIndex(7),
                        lambda: w.tools.setCurrentIndex(1)):
            command()
            self.assertEqual(w.tools.currentIndex(), 2)
            self.assertEqual(v.tool, "pen")
            self.assertEqual(v.mask_draft(), self.path)
        self.assertFalse(cancelled)
        self.assertIn("取消", w.readout.text())
        v._mask_panel.cancel.click()
        self.assertEqual(len(cancelled), 1)
        self.assertIsNone(v.mask_draft())
        w.tools.setCurrentIndex(7)
        self.assertEqual(v.tool, "compare")

    def test_commit(self):
        w, v = self.w, self.v
        w.tools.setCurrentIndex(0)
        click_point(v, (1640, 1600))
        click_point(v, self.start)
        self.assertTrue(v.mask_draft().closed)
        self.assertFalse(v.set_tool("pan"))
        self.assertTrue(v.commit_mask())
        self.assertEqual(len(w.history), 1)
        self.assertIsNone(v.mask_draft())
        w.tools.setCurrentIndex(0)
        self.assertEqual(v.tool, "pick")
        self.assertEqual(len(v.masks()[0].nodes), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
