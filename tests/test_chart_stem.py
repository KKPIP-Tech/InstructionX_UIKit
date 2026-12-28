# -*- coding: utf-8 -*-
"""采样间隔、键盘读取与焦点策略。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.field_data import Field
from InstructionX_UIKit.charts import templates as t
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def view(self, option):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(option)
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_interval(self):
        v = self.view(t.stem([0.,1.,None,-2.,4.],symbol="diamond"))
        rods,dots = v.series_renderers
        self.assertEqual(rods.gaps,[(1,3)])
        self.assertEqual(len(dots._hits),4)
        changes=[]
        v.cursor_changed.connect(lambda x:changes.append(x["x"]))
        for k in (Qt.Key_Home,Qt.Key_Right,Qt.Key_Right,Qt.Key_End,Qt.Key_Left):
            QTest.keyClick(v,k)
        self.assertEqual(changes,[0,1,3,4,3])
        self.assertEqual(v.item_at(dots._hits[2][1]["pos"])["sourceIndex"],3)
        old = v._keyboard_policy
        v.set_option({"series":[{"type":"line","data":[1,2]}]})
        self.assertEqual(v.focusPolicy(),old)
        QTest.keyClick(v,Qt.Key_End)
        self.assertEqual(len(changes),5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
