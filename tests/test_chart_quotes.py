# -*- coding: utf-8 -*-
"""盘口增删和缺号、四价和成交量聚合。"""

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
from InstructionX_UIKit.charts.quotes import DepthBook, aggregate
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def view(self, option):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(option)
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_order(self):
        book = DepthBook([(8,3),(9,1),(10,2)], [(11,2),(12,4)], sequence=3)
        self.assertTrue(book.apply([(8,0),(9,4)],sequence=4))
        opts = book.option(names=("b","a"))
        self.assertEqual(opts["spread"],1)
        self.assertEqual([x["value"] for x in opts["series"][0]["data"]], [[9,6],[10,2]])
        self.assertFalse(book.apply([(9,1)],sequence=6))
        self.assertFalse(book.apply([(9,3)],sequence=5))
        self.assertTrue(book.needs_snapshot)
        self.assertEqual(book.bids[9],4)
        v = self.view(opts)
        self.assertEqual(v.item_at(v.primary_coord().map_point(10,2))["quantity"],2)
        book.replace([(10,1)],[],sequence=7)
        self.assertTrue(book.apply([],[(13,1)],sequence=8))

    def test_ohlc(self):
        data = [[2,3,1,5],[4,3,2,4],None,[3,2,1,3]]
        volume = [5,6,None,4]
        self.assertEqual(aggregate(data,volume,[(0,2),(2,3),(3,4)]),([[2,3,1,5],None,[3,2,1,3]],[11,None,4]))
        cats = ["a","a","b","c"]
        r, = self.view(t.ohlc_bar(cats,data)).series_renderers
        self.assertIsNone(r.value_at_index(2))
        self.assertEqual(r.value_at_index(1)["value"],data[1])
        top,bottom = [self.view(o) for o in t.price_volume(cats,data,volume,names=["p","v"],hollow=True)]
        self.assertFalse(bottom.series_renderers[0].value_at_index(1)["up"])
        self.assertEqual(top.primary_coord().x_axis.categories,bottom.primary_coord().x_axis.categories)
        with self.assertRaises(ValueError):
            t.price_volume(cats,data,[5,6,1,4],names=["p","v"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
