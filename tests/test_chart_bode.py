# -*- coding: utf-8 -*-
"""波特幅相、缺口和对数轴联动。"""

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

    def test_frequency(self):
        opts = t.bode([[0,0,1],[1,-1,170],[10,-3,-170],[100,None,None],[1000,-8,-135]],
                      cutoff=10,names=("A","B"))
        pair = t.linked_charts(*opts,ratio=(1,1))
        self.addCleanup(pair.close)
        for chart in (pair.top,pair.bottom):
            chart._layout_all()
            coord = chart.primary_coord()
            axis = coord.x_axis
            self.assertEqual(axis.ticks(),[1,10,100,1000])
            for i,x in enumerate((1,10,100,1000)):
                self.assertAlmostEqual(axis.map(x,0,300),i*100)
                self.assertAlmostEqual(axis.invert(i*100,0,300),x)
            self.assertEqual(len(chart.series_renderers[0].runs),2)
        series = pair.bottom.series_renderers[0]
        self.assertEqual(series.runs[0][-1][3],190)
        self.assertEqual(series.runs[1][0][3],-135)
        pair.top.set_cursor(10)
        pair.bottom.set_view_range(5,150)
        self.assertEqual(pair.bottom._links.cursor,10)
        self.assertEqual(pair.top.primary_coord().x_axis.vmin,5)
        self.assertEqual(pair.top.primary_coord().x_axis.vmax,150)

    def test_window(self):
        o,_ = t.bode([[1,2,0],[10,3,0],[100,2,0]],names=("a","b"))
        o["dataZoom"]={"type":"inside","start":0,"end":50}
        v = self.view(o)
        self.assertAlmostEqual(v.primary_coord().x_axis.vmax,10)
        with self.assertRaises(ValueError):
            v.update_option({"xAxis":{"min":0}})
        self.assertEqual(v.option()["xAxis"]["min"],1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
