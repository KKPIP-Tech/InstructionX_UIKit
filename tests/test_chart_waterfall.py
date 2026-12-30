# -*- coding: utf-8 -*-
"""瀑布图的跨窗累计、局部修订与小计。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.series_distribution import balances
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Totals(unittest.TestCase):
    def test_balances(self):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        first = [dict(kind="start", value=80), dict(kind="delta", value=25),
                 dict(kind="delta", value=-12), dict(kind="subtotal")]
        v.set_option({"animation": False, "xAxis": {"type": "category"},
                      "series": [{"type": "waterfall", "name": "w", "data": first}]})
        r, = v.series_renderers
        self.assertEqual([x["after"] for x in r._values], [80, 105, 93, 93])
        extra = [dict(kind="delta", value=7), dict(kind="total")]
        self.assertTrue(v.append_series_data(0, extra, sequence=1, capacity=4))
        v._layout_all()
        self.assertEqual([x["after"] for x in r._values], [93, 93, 100, 100])
        self.assertEqual(v.option()["series"][0]["opening"], 105)
        self.assertTrue(v.patch_series_data(0, {"start": 0, "end": 1,
                              "rows": [dict(kind="delta", value=-42)]}, base_revision=1, revision=2))
        v._layout_all()
        self.assertEqual([x["after"] for x in r._values], [63, 63, 70, 70])
        self.assertEqual(r.value_at_index(3)["value"], 70)
        with self.assertRaises(ValueError):
            v.append_series_data(0, [{"kind": "broken"}], sequence=2, capacity=4)
        self.assertEqual(v.option()["series"][0]["opening"], 105)

    def test_reference(self):
        data = [dict(kind="start", value=108), *[dict(kind="delta", value=x)
                for x in [-16, 12, -24, 8, -18]], dict(kind="total")]
        self.assertEqual(list(balances(data))[-1], ("total", 70, 70))


if __name__ == "__main__":
    unittest.main(verbosity=2)
