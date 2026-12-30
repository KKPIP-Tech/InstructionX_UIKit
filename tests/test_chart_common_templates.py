# -*- coding: utf-8 -*-
"""验证常用组合的零值、极端数据、排序、原值及换数。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts import templates as t
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Templates(unittest.TestCase):
    def view(self, option):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(800, 420)
        v.set_option(option)
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_percent(self):
        opt = t.percent_bar(["a", "b", "c"], {"A": [30, 0, -5], "B": [10, 0, -45]}, label_min=20)
        self.assertIsNone(opt["series"][0]["data"][1]["percent"])
        self.assertEqual(opt["series"][0]["data"][2]["percent"], -10)
        v = self.view(opt)
        bar = v.series_renderers[0]
        info = v.item_at(bar._bars[0]["rect"].center())
        self.assertEqual((info["rawValue"], info["percent"], info["denominator"]), (30, 75, 40))
        v.set_option(t.percent_bar(["d"], {"C": [1]}))
        self.assertEqual(len(v.series_renderers), 1)
        with self.assertRaises(ValueError):
            t.percent_bar(["a"], {"x": [1, 2]})

    def test_population(self):
        v = self.view(t.population([("x", 1, 2), ("y", 5, 4)], names=["a", "b"], gap=2))
        a, b = [s._bars[0]["rect"] for s in v.series_renderers]
        self.assertLess(a.right(), b.left())
        self.assertAlmostEqual(2*a.width(), b.width())
        self.assertEqual(v.item_at(a.center())["rawValue"], 1)
        self.assertEqual(v.item_at(b.center())["difference"], 1)

    def test_sparkline_control(self):
        s = t.sparkline([2, 4, None], limits=[0, 8])
        self.assertEqual(s["series"][1]["sourceIndices"], [1])
        self.view(s)
        self.view(t.sparkline([]))
        c = t.control_chart([1, 5, 3], center=2, low=0, high=[4, 4, 5],
                            names=["obs", "center", "low", "high", "outside"])
        self.assertEqual(c["series"][-1]["sourceIndices"], [1])
        self.view(c)
        with self.assertRaises(ValueError):
            t.control_chart([0], center=2, low=4, high=9, names=[])

    def test_pareto(self):
        a, b = t.pareto([("a", 2), ("b", 4), ("c", 4)], names=("n", "%"))
        self.assertEqual(a["series"][0]["sourceIndices"], [1, 2, 0])
        self.assertEqual(b["series"][0]["firstCrossing"], 1)
        self.assertEqual(b["series"][0]["data"], [40, 80, 100])
        self.view(a)
        self.view(b)
        zero, cum = t.pareto([("a", 0)], names=("n", "%"))
        self.assertEqual(cum["series"][0]["data"], [None])
        self.view(cum)

    def test_rings(self):
        v = self.view(t.progress_ring([dict(name="load", value=6, target=5),
                                       dict(name="disk", value=3, target=0)]))
        a, b = v.series_renderers
        self.assertIsNone(b.opt["progress"]["ratio"])
        self.assertEqual(a.opt["progress"]["ratio"], 1.2)
        with self.assertRaises(ValueError):
            t.progress_ring([dict(name="a", value=1, target=1)]*10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
