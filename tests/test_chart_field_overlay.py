# -*- coding: utf-8 -*-
"""场叠加的物理坐标、版本和斜率方向。"""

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


class Overlay(unittest.TestCase):
    def test_frame(self):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        z = dict(values=[[20, 30], [40, 50]])
        uv = dict(values=[[[1, 0], [0, 1]], [[0, -1], [1, 0]]])
        v.set_option(t.field_overlay(z, uv, [25, 35, 45], names=["T", "C", "V"]))
        self.assertAlmostEqual(v.probe(.5, .5, series="C")["value"], 35)
        self.assertFalse(v.submit_frame({"T": z}, sequence=1, timestamp_ns=11))
        self.assertEqual(v.data_status()["reason"], "incomplete-group")
        with self.assertRaises(ValueError):
            v.set_series_data("T", z)
        for bad in (dict(uv, x=[0, 2]), dict(uv, timestamp_ns=12)):
            with self.assertRaises(ValueError):
                v.submit_frame({"T": z, "V": bad}, sequence=1, timestamp_ns=11)
        self.assertFalse(v.data_status()["revisions"])
        self.assertTrue(v.submit_frame({"T": dict(values=[[0, 1], [2, 3]]), "V": uv},
                                       sequence=1, timestamp_ns=11))
        self.assertAlmostEqual(v.probe(.5, .5, series="C")["value"], 1.5)
        self.assertEqual(v.probe(.5, .5, series="C")["fieldRevision"], 1)

    def test_slope(self):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.set_option(t.slope_field([[0, 0, 0], [1, 1, np.inf], [2, 2, np.nan]],
                                   [[[0, 0], [2, 2]]], initial=[[0, 0]]))
        v._layout_all()
        a, b = v.series_renderers[0]._arrows
        self.assertEqual(a[2].y(), 0.)
        self.assertEqual(b[2].x(), 0.)
        self.assertFalse(ready_image(v).isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
