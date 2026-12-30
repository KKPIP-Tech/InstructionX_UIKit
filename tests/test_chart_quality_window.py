# -*- coding: utf-8 -*-
"""核对误差图类目轴缩放后的原行和非对称误差。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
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

    def test_errors(self):
        x = np.arange(256)
        data = np.column_stack([x,x,x-1.,x+3.])
        data[77,1:] = np.nan
        w = self.view(dict(animation=False,xAxis=dict(type="category",data=[str(i%5) for i in x]),
               series=[dict(type="errorBar",name="测量",data=data)]))
        w.set_view_range(73,109)
        w._layout_all()
        r, = w.series_renderers
        self.assertIsNone(r.value_at_index(4))
        for i in (0,1,15,36):
            h = r.value_at_index(i)
            j = 73+i
            self.assertEqual((h["index"],h["low"],h["center"],h["high"]),(j,j-1.,j,j+3.))
            self.assertEqual(r.hit_test(h["pos"])["index"],j)


if __name__ == "__main__":
    unittest.main(verbosity=2)
