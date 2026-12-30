# -*- coding: utf-8 -*-
"""流线终止、方向与站点观测的来向、时效和逐项修订。"""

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
from InstructionX_UIKit.charts.series_flow import integrate_flow, wind_code
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Flow(unittest.TestCase):
    def view(self, series):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.set_option(dict(animation=False, series=series))
        v._layout_all()
        return v

    def test_wind(self):
        self.assertEqual([wind_code(n) for n in [0, 5, 10, 50, 65]],
                         [(0, 0, 0), (0, 0, 1), (0, 1, 0), (1, 0, 0), (1, 1, 1)])
        d = [dict(id="a", x=1, y=1, u=65, v=0, time=2),
             dict(id="b", x=3, y=3, u=0, v=0, time=12)]
        v = self.view([dict(type="windBarb", now=15, maxAge=8, data=d)])
        r, = v.series_renderers
        a, b = [v.item_at(r._coord.map_point(i, i)) for i in [1, 3]]
        self.assertTrue(a["stale"])
        self.assertEqual(a["direction"], 270.)
        self.assertTrue(b["calm"])
        self.assertIsNone(b["direction"])
        self.assertTrue(v.patch_series_data(0, {"items": {"a": {"u": 0, "v": -50, "time": 14}}},
                                           base_revision=0, revision=1))
        a = v.item_at(r._coord.map_point(1, 1))
        self.assertEqual((a["id"], a["stale"], a["direction"]), ("a", False, 0))
        self.assertFalse(ready_image(v).isNull())

    def test_paths(self):
        paths = [dict(id="A", seed=[0, 0], points=[[0, 0, 1], [1, 1, 2], [2, 0, 4]])]
        v = self.view([dict(type="streamline", data=paths)])
        r, = v.series_renderers
        self.assertGreater(len(r.directions), 1)
        self.assertLess(r.directions[0][1].y(), 0)
        self.assertGreater(r.directions[-1][1].y(), 0)
        self.assertEqual(v.item_at(r._coord.map_point(.5, .5))["id"], "A")
        self.assertTrue(v.set_series_data(0, [], revision=2))
        v._layout_all()
        self.assertEqual(r.paths, [])

    def test_integral(self):
        values = np.zeros((5, 6, 2))
        values[:, :, 0] = 3
        data = dict(values=values)
        a, = integrate_flow(data, [[1, 1]], step=.5)
        np.testing.assert_allclose(a["points"][-1], [5, 1, 3])
        mask = np.zeros((5, 6), bool)
        mask[:, 3] = True
        b, = integrate_flow(dict(data, mask=mask), [[1, 1]], step=.5)
        np.testing.assert_allclose(b["points"][-1], [2, 1, 3])
        v = self.view([dict(name="v", type="vectorField", data=data),
                       dict(type="streamline", fieldRef="v", seeds=[[1, 1]], step=.5)])
        self.assertEqual(len(v.series_renderers[1].paths), 1)
        v.set_series_data("v", dict(values=values*0), revision=1)
        v._layout_all()
        self.assertEqual(v.series_renderers[1].paths, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
