# -*- coding: utf-8 -*-
"""右连续累计分布、重复值、填色缺口和基线极值。"""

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

    def test_threshold(self):
        v = self.view(t.ecdf([1.,3.,3.,7.,8.,None, np.nan],guides=[4.]))
        c = v.primary_coord()
        hits = [v.item_at(c.map_point(x,.3)) for x in [1.,2.,3.,4.,8.]]
        self.assertEqual([h["value"] for h in hits],[.2,.2,.6,.6,1.])
        self.assertEqual(hits[2]["count"],2)
        self.assertEqual(hits[3]["sourceIndices"],[1,2])

    def test_gaps(self):
        samples = np.r_[np.ones(9000),np.nan,np.ones(1000)]
        samples[451:454] = [0.,3.,-10.]
        palette = ch.core.default_palette()
        v = self.view(t.filled_area(samples,baseline=-13,area_style={"gradient":[[0,palette[0]],[1,palette[1]]]}))
        r, = v.series_renderers
        self.assertEqual(len(r.visible_runs),2)
        self.assertTrue({452,453}.issubset({node[1] for node in r.visible_runs[0]}))
        self.assertLessEqual(v.primary_coord().y_axis.vmin,-13)
        self.assertEqual(r.visible_runs[1][0][1],9001)
        samples[450:455] = [1.,-1.,3.,-10.,1.]
        u = self.view(t.filled_area(samples,baseline=0.))
        run = u.series_renderers[0].visible_runs[0]
        self.assertTrue(set(range(450,455)).issubset({node[1] for node in run}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
