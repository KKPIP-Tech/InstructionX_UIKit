# -*- coding: utf-8 -*-
"""价量档合并守恒、成交修订与缩放。"""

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

    def test_profile(self):
        v = self.chart("volumeProfile", [[5, 6, 4, 7], [6, 7, 21, 3], [5, 6, 1, 2]])
        r, = v.series_renderers
        self.assertEqual(r.total, 38)
        info = v.item_at(r._coord.map_point(3, 5.5))
        self.assertEqual((info["buy"], info["sell"], info["sourceIndices"]), (5, 9, [0, 2]))
        self.assertAlmostEqual(info["share"], 14/38)
        self.assertTrue(v.item_at(r._coord.map_point(4, 6.2))["peak"])
        with self.assertRaises(ValueError):
            v.set_series_data(0, [[1, 3, 1, 2], [2, 4, 1, 1]])
        v.patch_series_data(0, {"start": 1, "end": 2, "rows": [[6, 7, 0, 0]]},
                            base_revision=0, revision=1)
        v._layout_all()
        self.assertEqual(r.total, 14)

    def test_footprint(self):
        v = self.chart("footprint", [dict(id="a", value=[1, 40, 5, 6]),
                                     dict(id="b", value=[1, 40, 2, 25]), dict(id="c", value=[2, 41, 8, 1])])
        r, = v.series_renderers
        self.assertEqual(r.totals, (15, 32))
        q = r._coord.map_point(1, 40)
        hit = v.item_at(q)
        self.assertEqual((hit["value"], hit["sourceIndices"]), (24, [0, 1]))
        self.assertTrue(hit["imbalance"])
        self.assertTrue(v.patch_series_data(0, {"items": {"b": {"value": [1, 40, 0, 0]}}},
                                          base_revision=0, revision=1))
        self.assertEqual(v.item_at(q)["value"], 1)
        self.assertEqual(r.totals, (13, 7))
        with self.assertRaises(ValueError):
            v.set_series_data(0, [[1, 1, 1, -2]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
