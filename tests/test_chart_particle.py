# -*- coding: utf-8 -*-
"""粒子时间重排、重生、断开与换源边界。"""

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
    def chart(self, kind, data, *, options=None, **style):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(dict(animation=False, series=[dict(type=kind, data=data, **style)], **(options or {})))
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_order(self):
        source = [[1,0,0,0], [1,2,2,2], [1,1,1,1], [1,-1,-1,1], [1,6,3,2], [1,7,30,2],
                  [1,8,30,2], [1,8,31,2], [2,1,1,1], [2,3,1,None], [2,4,1,1]]
        v = self.chart("particleTrace",source,lateness=1,maxGap=2,maxJump=10, ageColor=ch.core.default_palette()[1])
        r, = v.series_renderers
        self.assertEqual(r.dropped, [3])
        self.assertEqual([[p[0] for p in group] for group in r.paths[1]], [[0,2,1],[4],[5,7]])
        self.assertEqual(len(r.paths[2]),2)
        self.assertEqual([i["dataIndex"] for _,i in r._hits if i["head"]], [7,10])
        v.set_series_data(0,[*source, dict(id=1,t=9,x=2,y=2,reborn=True)])
        v._layout_all()
        self.assertEqual(len(r.paths[1][0]), 1)
        v.reset_data_source()
        self.assertEqual(len(r.paths), 2)
        self.assertTrue(v.append_series_data(0, [[1,0,1,1]],sequence=0, capacity=3))
        v._layout_all()
        self.assertEqual(list(r.paths),[1])
        self.assertEqual(r.paths[1][0][0][1],0)

    def test_tail(self):
        r, = self.chart("particleTrace",[[1,i,i,1] for i in range(100)],tailLength=7,lifetime=5).series_renderers
        self.assertEqual(len(r.paths[1][0]), 6)
        self.assertEqual(r.paths[1][0][0][1],94)


if __name__ == "__main__":
    unittest.main(verbosity=2)
