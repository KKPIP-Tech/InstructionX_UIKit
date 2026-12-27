# -*- coding: utf-8 -*-
"""媒体工作台在 980 像素触控宽度保留剪辑策略和蒙版入口。"""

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
from _media_wait import until


class NarrowWorkbench(unittest.TestCase):
    def test_step_buttons(self):
        v = lessons()["media_workbench"].window()
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.show()
        set_language("en")
        self.addCleanup(set_language, "zh")
        density = DensityManager(v)
        density.apply("touch")
        v.resize(980, 760)
        until(lambda: v.video.map_from_source((10, 10)) is not None and v.nodes.isVisible(), 10)
        QTest.qWait(80)
        self.assertEqual(v.width(), 980)
        for w in (v.magnet, v.links, v.follow, v.snap, v.audible, v.pack, v.cut):
            self.assertGreaterEqual(w.width()+1, w.sizeHint().width(), w)
        for w in (v.prev_node, v.next_node, v.add_node, v.earlier, v.later):
            self.assertTrue(w.isVisible())
            self.assertEqual(w.accessibleName(), w.toolTip())
            self.assertTrue(w.toolTip())
            self.assertGreaterEqual(min(w.width(), w.height()), 44)
        initial = v._node
        QTest.mouseClick(v.prev_node, Qt.LeftButton)
        self.assertNotEqual(v._node, initial)
        QTest.mouseClick(v.next_node, Qt.LeftButton)
        self.assertEqual(v._node, initial)
        before = len(v.video.masks()[0].nodes)
        QTest.mouseClick(v.add_node, Qt.LeftButton)
        self.assertEqual(len(v.video.masks()[0].nodes), before+1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
