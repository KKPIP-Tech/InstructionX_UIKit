# -*- coding: utf-8 -*-
"""相等样本排布与拥挤聚合保留实际数值。"""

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

    def test_swarm(self):
        a = [dict(id=i, value=["A", 12]) for i in range(20)]
        v = self.chart("beeswarm", a, symbolSize=12, groupWidth=58,
                       options={"xAxis": {"type": "category", "data": ["A"]}})
        r, = v.series_renderers
        self.assertEqual(sum(row["count"] for _, row in r._hits), len(a))
        self.assertGreater(len(r._hits), 2)
        y = r._coord.map_point(0, 12).y()
        xs = sorted(row["pos"].x() for _, row in r._hits)
        self.assertTrue(np.all(np.diff(xs) >= 12))
        self.assertEqual([row["pos"].y() for _, row in r._hits], [y]*len(xs))
        self.assertEqual(len(r.selected_in(r._coord.plot)), len(a))
        v.append_series_data(0, [dict(id=20, value=["A", 14])], sequence=1, capacity=20)
        v._layout_all()
        self.assertEqual({x["id"] for x in r._points}, set(range(1, 21)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
