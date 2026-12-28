# -*- coding: utf-8 -*-
"""非折线系列的统计与旧插件兼容。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Counts(unittest.TestCase):
    def test_mixed(self):
        chart = ch.ChartWidget()
        self.addCleanup(chart.close)
        chart.resize(620, 380)
        chart.set_option({"animation": False,
                          "series": [{"type": "bar", "data": [2, 4, 6]},
                                     {"type": "scatter", "data": [[0, 3], [2, 7]]}]})
        result = chart.benchmark(1)
        self.assertEqual(result["points"], 3)
        self.assertIsNone(result["gpu_ms"])
        self.assertFalse(result["gl"])
        self.assertEqual(result["budget_ms"], 1000 / 90)
        info = chart._perf_snapshot()
        self.assertEqual(info["screen_points"], 5)
        self.assertEqual(info["series_primitives"], (3, 2))

    def test_no_geometry(self):
        chart = ch.ChartWidget()
        self.addCleanup(chart.close)
        ch.register_series("_legacy", ch.SeriesRenderer)
        self.addCleanup(ch.SERIES_REGISTRY.pop, "_legacy")
        chart.set_option({"animation": False, "series": [{"type": "_legacy", "data": [7]}]})
        self.assertEqual(chart._perf_snapshot()["series_primitives"], (None,))
        self.assertFalse(chart.overload_limited())
        self.assertEqual(chart.benchmark(1)["points"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
