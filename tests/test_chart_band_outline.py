# -*- coding: utf-8 -*-
"""断带、端点重合与往返动画的数值和列表几何对照。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import T
import numpy as np

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_animation(self):
        x = np.arange(375)
        y = np.sin(x*.34)
        data = np.column_stack((x,y-1,y+1))
        data[19,2] = data[19,1]
        data[20] = np.nan
        data[210:214] = np.nan
        def build(a):
            return self.view(dict(animation=False,xAxis=dict(min=0,max=375),yAxis=dict(min=-3,max=3),
                                  series=[dict(type="rangeArea",data=a)]))._series[0]
        a,b = build(data),build(data.tolist())
        source = a._rows
        x,y,z = (c.copy() for c in (source.px,source.top,source.bottom))
        for t in (0.,.2,.5,.6,1.,.7,.4):
            self.assertEqual(a.geometry(t).items,b.geometry(t).items)
        for expected,actual in zip((x,y,z),(source.px,source.top,source.bottom)):
            np.testing.assert_equal(expected,actual)


if __name__ == "__main__":
    unittest.main(verbosity=2)
