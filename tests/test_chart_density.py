# -*- coding: utf-8 -*-
"""密度图统一标尺、等宽选项、分位和负密度拒绝。"""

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

    groups = [dict(name="a", density=[[0, 0], [1, 2], [2, 0]], median=1, quantiles=[.5, 1.5]),
              dict(name="b", density=[[0, 0], [1, 1], [2, 0]], median=.8)]

    def test_violin(self):
        v = self.chart("violin", self.groups, options={"xAxis": {"type": "category", "data": ["a", "b"]}})
        r, = v.series_renderers
        widths = [shape.boundingRect().width() for shape, *_ in r._shapes]
        self.assertAlmostEqual(widths[0], 2*widths[1])
        hit = v.item_at(r._coord.map_point(0, 1))
        self.assertEqual(hit["median"], 1)
        self.assertAlmostEqual(hit["peers"][1]["density"], 1)
        v.update_series(0, {"equalWidth": True})
        v._layout_all()
        self.assertEqual(len({shape.boundingRect().width() for shape, *_ in v.series_renderers[0]._shapes}), 1)
        with self.assertRaises(ValueError):
            v.set_series_data(0, [dict(density=[[0, 0], [1, -1]])])

    def test_ridges(self):
        v = self.chart("ridgeline", self.groups, overlap=.8, options={"xAxis": {"type": "value"},
                                       "yAxis": {"type": "category", "data": ["a", "b"]}})
        shape = v.series_renderers[0]._shapes[0][0]
        hit = v.item_at(shape.boundingRect().center())
        self.assertAlmostEqual(hit["density"], 2.)
        v.set_series_data(0, [dict(name="empty", density=[])])
        v._layout_all()
        self.assertFalse(v.series_renderers[0]._shapes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
