# -*- coding: utf-8 -*-
"""多面板的同名类目不相互占用柱宽。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class PanelRanges(unittest.TestCase):
    def test_independent_lanes(self):
        w = ch.ChartWidget()
        w.resize(680,432)
        opt = dict(animation=False,grid=[{},{}],xAxis=dict(type="category",data=["A","B"]),yAxis=[dict(gridIndex=i,min=0,max=10) for i in range(2)],
                    series=[dict(type="rangeBar",data=[[0,1,6]],name=str(i),gridIndex=i,yAxisIndex=i) for i in range(2)])
        w.set_option(opt)
        w._layout_all()
        for s in w.series_renderers:
            path, info = s._hits[0]
            self.assertEqual(info["lane"],0)
            self.assertAlmostEqual(info["pos"].x(), s._coord.map_point(0,1).x())
            self.assertGreater(path.boundingRect().width(), .30*s._coord.plot.width())
            self.assertEqual(s.hit_test(info["pos"])["series"],s.name)
        w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
