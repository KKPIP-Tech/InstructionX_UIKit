# -*- coding: utf-8 -*-
"""验证直方图各端点、反向坐标、箱间空隙、清空和缩放。"""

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

    def test_all_edges(self):
        for xlo,xhi in [(0.,55.),(55.,0.),(.42,-.08),(-.08,.42)]:
            for low,high in [(0,60),(60,0)]:
                cuts = np.linspace(min(xlo,xhi),max(xlo,xhi),56)
                bins = np.column_stack((cuts[:-1],cuts[1:],np.arange(1,56)))
                w = self.view(dict(animation=False,xAxis=dict(type="value",min=xlo,max=xhi),
                                   yAxis=dict(type="value",min=low,max=high),
                                   series=[dict(type="histogram",data=bins)]))
                r, = w.series_renderers
                for i,edge in enumerate(cuts):
                    pos = r._coord.map_point(edge,.5)
                    found = r.hit_test(pos)
                    self.assertIsNotNone(found,(i,pos,xlo,xhi,low,high))
                    self.assertEqual(found["index"],min(54,i))
                    self.assertEqual(found["count"],min(55,i+1))
                    self.assertEqual(r._nearest_value(None,edge)["index"],min(i,54))
                self.assertIsNone(r.hit_test(r._coord.map_point(cuts[0],40)))
                if xlo > xhi:
                    continue
                self.assertTrue(w.set_view_range(cuts[9],cuts[27]))
                w._layout_all()
                for i in range(9,27):
                    pos = r._coord.map_point(cuts[i],.5)
                    self.assertEqual(r.hit_test(pos)["index"],i)

    def test_gap(self):
        w = self.view(dict(animation=False,xAxis=dict(type="value"),series=[
            dict(type="histogram",data=[[0,1,2],[2,3,4]])]))
        r, = w.series_renderers
        for x in [1,1.5]:
            self.assertIsNone(r.hit_test(r._coord.map_point(x,1)))
            self.assertIsNone(r._nearest_value(None,x))
        for x,i in [(0,0),(2,1),(3,1)]:
            self.assertEqual(r.hit_test(r._coord.map_point(x,1))["index"],i)
        self.assertTrue(w.set_series_data(0, []))
        w._layout_all()
        self.assertIsNone(r.hit_test(r._coord.map_point(0,0)))
        self.assertIsNone(r._nearest_value(None,0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
