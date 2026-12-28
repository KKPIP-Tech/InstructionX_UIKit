# -*- coding: utf-8 -*-
"""检查密集量价图窗口、停牌、汇总、反查和迟到修订。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor
from InstructionX_UIKit.charts.cartesian_style import enabled, geometry
from InstructionX_UIKit.charts.primitives import Shape,Label
from InstructionX_UIKit.charts.canvas_map import _CanvasStyled
from InstructionX_UIKit.charts.templates import percent_bar
from InstructionX_UIKit.charts import templates as t
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_same_boundaries(self):
        n = 2422
        p = [[10+j%5,11+j%7,9-j%4,24+j%8] for j in range(n)]
        v = [i%200 for i in range(n)]
        p[4]=v[4]=None
        options = t.price_volume([str(i) for i in range(n)],p,v,names=["甲","乙"])
        a,b = [self.view(o) for o in options]
        def summary(view):
            return view.export_data("summary")["series"][0]["data"]
        upper,lower = summary(a),summary(b)
        self.assertLess(len(upper),260)
        self.assertEqual(len(upper),len(lower))
        self.assertEqual(sum(x["count"] for x in upper),n-1)
        for price,volume in zip(upper,lower):
            first,end = price["sourceRange"]
            self.assertEqual(volume["sourceRange"],(first,end))
            self.assertFalse(first<=4<end)
            rows = p[first:end]
            self.assertEqual(price["value"],[rows[0][0],rows[-1][1],min(r[2] for r in rows),
                                               max(r[3] for r in rows)])
            self.assertEqual(volume["value"],sum(v[first:end]))
            self.assertEqual(volume["up"],rows[-1][1]>=rows[0][0])
            self.assertGreaterEqual(b.primary_coord().y_axis.vmax,volume["value"])
        for w,raw in ((a,p),(b,v)):
            r, = w.series_renderers
            self.assertEqual(r.value_at_index(2)["value"],raw[2])
            self.assertIsNone(r.value_at_index(4))
            w.set_view_range(56,70)
            self.assertEqual(len(summary(w)),15)
            self.assertEqual(r.value_at_index(0)["value"],raw[56])
            self.assertFalse(r.value_at_index(0)["aggregated"])

    def test_shape_hit_and_repair(self):
        s = dict(type="candlestick",data=[[1.,4.,0.,6.],[4.,2.,2.,7.]],hollow="up",
                 lowerWickWidth=3.,upperWickWidth=5.,itemStyle=dict(borderWidth=2.))
        config = dict(xAxis=dict(type="category",data=["一","二"]),series=[s],animation=False)
        old = self.view(config)
        self.assertEqual(old.series_renderers[0].value_at_index(1)["value"],2.)
        w = self.view(dict(config,chartStyle=dict(preset="analysis")))
        r, = w.series_renderers
        g = geometry(r,1.)
        self.assertTrue(g.canvas().commands)
        self.assertEqual([b.width for b in g.items],[5.,3.,2.,5.,2.])
        self.assertIsNone(g.items[2].fill)
        self.assertIsNotNone(g.items[-1].fill)
        self.assertEqual(r.hit_test(w.primary_coord().map_point(1,3.))["value"],s["data"][1])
        before = w.export_image()
        with self.assertRaisesRegex(ValueError,"最高最低"):
            w.set_series_data(0,[[0.,3.,2.,4.]])
        self.assertEqual(w.export_image(),before)
        with self.assertRaisesRegex(ValueError,"minBandWidth"):
            w.update_series(0,dict(minBandWidth=0.))
        self.assertTrue(w.patch_series_data(0,dict(start=1,end=2,rows=[[2.,4.,1.,5.]]),
                                           base_revision=0,revision=1))
        self.assertNotEqual(w.export_image(),before)
        self.assertEqual(r.value_at_index(1)["value"],[2.,4.,1.,5.])

    def test_pair_revision(self):
        o = t.price_volume(["甲","乙"],[[4.,5.,3.,8.],[1.,3.,1.,4.]],[5.,9.],
                           names=["上","下"],min_band_width=1200)
        w = t.linked_charts(*o)
        self.addCleanup(w.close)
        top,bottom = [o1["series"][0]["data"] for o1 in o]
        raw = bottom[1].copy()
        top[1] = [5.,4.5,4.,6.]
        self.assertTrue(w.set_data(top,bottom,revision=3))
        self.assertEqual(bottom[1],raw)
        for view in (w.top,w.bottom):
            self.assertTrue(view.export_data("summary")["series"][0]["data"][0]["up"])
            self.assertFalse(view.series_renderers[0].value_at_index(1)["up"])
        with self.assertRaisesRegex(ValueError,"缺口"):
            w.set_data([None,top[1]],bottom,revision=4)
        self.assertEqual(w.bottom.data_status()["revisions"],{0:3})


if __name__ == "__main__":
    unittest.main(verbosity=2)
