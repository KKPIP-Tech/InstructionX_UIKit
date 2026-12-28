# -*- coding: utf-8 -*-
"""同像素正负极值和实际偏差读数。"""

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

    def test_peaks(self):
        a = np.full((36000, 2), 20.)
        a[:, 0] = np.arange(len(a))
        a[1100:1102, 1] = [29, 5]
        a[800, 1] = np.nan
        v = self.chart("horizon", a, baseline=20., bandWidth=3, bands=3)
        r, = v.series_renderers
        self.assertIn(1100, [hi for lo, hi in r.peaks])
        self.assertIn(1101, [lo for lo, hi in r.peaks])
        self.assertIsNone(r.value_at_index(800))
        self.assertEqual(r.value_at_index(1100)["band"], 3)
        self.assertTrue(r.value_at_index(1101)["overflow"])
        info = v.item_at(r._coord.map_point(1101, .5))
        self.assertAlmostEqual(info["deviation"], -15)
        with self.assertRaises(ValueError):
            v.update_series(0, {"bandWidth": 0})
        v.set_series_data(0, [[0, 12]])
        v._layout_all()
        self.assertEqual(r.value_at_index(0)["value"], 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
