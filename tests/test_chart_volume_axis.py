# -*- coding: utf-8 -*-
"""量价副图按同一可见区间分列，固定轴和同轴折线保留原义。"""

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


class Amount(unittest.TestCase):
    def view(self, *, limit=None, shared=False):
        from InstructionX_UIKit.charts.templates import price_volume
        n = 1827
        price,qty = [[5,7,4,8]]*n,[302]*n
        price[41] = qty[41] = None
        p,q = price_volume(list(map(str,range(n))),price,qty,names=["价格","成交量"])
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(850,540)
        series = p["series"] + [dict(q["series"][0],yAxisIndex=1,gridIndex=1)]
        if shared:
            series.insert(1,dict(type="line",data=[3700]*n,showSymbol=False,gridIndex=1,yAxisIndex=1))
        w.set_option(dict(p,animation=False,series=series,grid=[{},{}],
                          yAxis=[dict(gridIndex=0),dict(min=0,max=limit,gridIndex=1)]))
        w._layout_all()
        return w

    def test_bounds(self):
        w = self.view()
        price,volume = w._series
        for first,last in ((0,1826),(31,60),(0,1600),(920,980)):
            self.assertTrue(w.set_view_range(first,last))
            w._layout_all()
            self.assertIs(w.coords[0].x_axis,w.coords[1].x_axis)
            for a,b in zip(price._quote_groups,volume._quote_groups,strict=True):
                self.assertEqual(a["index"],b["index"])
                self.assertEqual(a["end"],b["end"])
                self.assertEqual(a["cx"],b["cx"])
                self.assertEqual(b["value"],302*(b["end"]-b["index"]))
                self.assertGreaterEqual(w.coords[1].y_axis.vmax,b["value"])
            self.assertLess(w.coords[0].y_axis.vmax,100)
            if last-first < 100:
                self.assertLess(w.coords[1].y_axis.vmax,604)

    def test_fixed(self):
        w = self.view(limit=800)
        self.assertEqual(w.coords[1].y_axis.vmax,800)
        self.assertGreater(max(v["value"] for v in w._series[-1]._quote_groups),800)

    def test_shared(self):
        w = self.view(shared=True)
        w.set_view_range(30,40)
        w._layout_all()
        self.assertGreaterEqual(w.coords[1].y_axis.vmax,3700)


if __name__ == "__main__":
    unittest.main(verbosity=2)
