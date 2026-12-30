# -*- coding: utf-8 -*-
"""质量图的非对称误差和负目标读数。"""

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

    def test_error(self):
        v = self.chart("errorBar", [[1, 8, 6, 15], [2, 12, None, 13]], definition="CI", sampleCount=18)
        r, = v.series_renderers
        info = v.item_at(r._coord.map_point(1, 7))
        self.assertEqual((info["low"], info["center"], info["high"]), (6, 8, 15))
        self.assertEqual(info["sampleCount"], 18)
        self.assertIsNone(r.value_at_index(1)["low"])
        with self.assertRaises(ValueError):
            v.set_series_data(0, [[1, 9, 4, 7]])
        self.assertTrue(v.set_series_data(0, [[1, 7, 7, 7]]))
        v._layout_all()
        self.assertEqual(r.value_at_index(0)["center"], 7)

    def test_bullet(self):
        rows = [dict(id="a", value=114, target=100, ranges=[40, 70, 100]),
                dict(id="b", value=-2, target=-4, ranges=[-8, -3, 0])]
        v = self.chart("bullet", rows, options={"yAxis": {"type": "category", "data": ["a", "b"]},
                                               "xAxis": {"type": "value"}})
        r, = v.series_renderers
        self.assertEqual(r._hits[0][1]["difference"], 14)
        self.assertEqual(v.item_at(r._hits[1][1]["pos"])["target"], -4)
        self.assertTrue(v.patch_series_data(0, {"items": {"a": {"value": 90}}}, base_revision=0, revision=1))
        v._layout_all()
        self.assertEqual(r._hits[0][1]["difference"], -10)
        with self.assertRaises(ValueError):
            v.set_series_data(0, [dict(rows[0], ranges=[10, 10])])


if __name__ == "__main__":
    unittest.main(verbosity=2)
