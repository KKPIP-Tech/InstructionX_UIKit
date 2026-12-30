# -*- coding: utf-8 -*-
"""轨迹扫频顺序、共轭来源、等比例与回放缺口。"""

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

    def test_nyquist(self):
        o = t.nyquist([[1,2,0],[2,1,1],[3,None,None],[4,-1,.2],[5,-1,0]],conjugate=True)
        v = self.view(o)
        c = v.primary_coord()
        a,b,k = v.series_renderers
        self.assertEqual(len(a.runs),2)
        self.assertAlmostEqual(c.map_point(1,0).x()-c.map_point(0,0).x(),
                               c.map_point(0,0).y()-c.map_point(0,1).y())
        hit = v.item_at(c.map_point(1,-1))
        self.assertEqual((hit["sourceIndex"],hit["frequency"]),(1,-2))
        self.assertEqual(hit["rawValue"],[2,1,1])

    def test_phase(self):
        o = t.phase_portrait([[0,1,0],[1,1,1],[2,1,.5],[6,.5,.2],[7,0,0]],until=6,tail=3,gap=2)
        v = self.view(o)
        r, = v.series_renderers
        self.assertEqual([len(nodes) for nodes in r.runs],[2,1])
        hit = v.item_at(v.primary_coord().map_point(1,1))
        self.assertEqual((hit["sourceIndex"],hit["time"]),(1,1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
