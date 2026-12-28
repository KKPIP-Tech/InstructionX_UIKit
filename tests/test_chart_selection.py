# -*- coding: utf-8 -*-
"""核验范围往返、类目偏移、同名系列与网格的源位置。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.axes import GridCoord
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.player import Player
from shiboken6 import delete
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Brush(unittest.TestCase):
    def view(self, **cfg):
        w=ch.ChartWidget()
        w.resize(780,490)
        self.addCleanup(w.close)
        w.set_option(dict(animation=False,brush={},**cfg))
        self.b = next(c for c in w.components if c.option_key=="brush")
        self.events = []
        w.selection_changed.connect(self.events.append)
        return w

    def test_same_names_and_resize(self):
        w = self.view(xAxis=dict(type="value",min=0,max=10),yAxis=dict(min=0,max=8),
          series=[dict(type="line",name="同名",data=[[1,3],[4,4],[6,4]]),
                  dict(type="scatter",name="同名",data=[[4,3],[8,6]])])
        self.assertTrue(w.set_brush_range((4,6),(3,4),origin=4))
        self.assertEqual(self.events[0]["origin"],4)
        self.assertEqual([d["seriesIndex"] for d in self.events[0]["items"]],[0,0,1])
        self.events[0]["items"][0]["rawValue"][1]=9
        self.assertEqual(w.option()["series"][0]["data"][1][1],4)
        self.assertFalse(w.set_brush_range((8,6)))
        self.assertFalse(w.set_brush_range((-12,-8)))
        self.assertFalse(w.set_brush_range((0,None)))
        self.assertEqual(len(self.events),1)
        w.resize(1050,590)
        w.set_view_range(2,5)
        w._layout_all()
        self.assertEqual([x["x"] for x in self.b.selected_items],[4,4])
        w.set_series_data(0,[[1,3],[4,1]])
        w._layout_all()
        self.assertEqual(len(self.b.selected_items),1)
        self.assertTrue(w.set_brush_range())
        self.assertFalse(self.events[-1]["items"])

    def test_categories(self):
        w=self.view(xAxis=dict(type="category",data=list("AABBCD")),
                    series=[dict(type="bar",data=[1,2,3,4,5,6])])
        w.set_view_range(1,4)
        self.assertTrue(w.set_brush_range((2,3)))
        self.assertEqual([d["sourceIndex"] for d in self.events[0]["items"]],[2,3])
        self.assertFalse(w.set_brush_range((1.,1.5)))
        self.assertTrue(w.set_brush_range((2,3)))
        self.assertEqual(len(self.events),1)

    def test_field_mask(self):
        w=self.view(series=[dict(type="scalarField",data=dict(x=[2,1,0],y=[1,0],
                   values=[[1.,2.,3.],[4.,5.,6.]],mask=[[1,0,0],[0,0,0]]))])
        self.assertTrue(w.set_brush_range((.5,2.),(0.,1.)))
        d=self.events[-1]["items"][0]
        self.assertEqual(d["count"],3)
        self.assertEqual(sorted(d["rawValue"]),[2.,4.,5.])
        self.assertEqual(sorted(d["sourceIndices"].tolist()),[[0,1],[1,0],[1,1]])
        self.assertFalse(d["rawValue"].flags.writeable)

    def test_gallery(self):
        for e in ENTRIES[24:]:
            with self.subTest(key=e.key):
                p=Player(e)
                try:
                    for c in p.views:
                        if not isinstance(c.primary_coord(),GridCoord):
                            continue
                        c.resize(740,459)
                        c.update_option(dict(brush={}))
                        c._layout_all()
                        b=next(a for a in c.components if a.option_key=="brush")
                        seen=[]
                        c.selection_changed.connect(seen.append)
                        g=c.primary_coord().plot.adjusted(10,10,-10,-10)
                        b.on_mouse_press(g.topLeft())
                        b.on_mouse_release(g.bottomRight())
                        self.assertTrue(seen[0]["items"])
                        c._layout_all(force=True)
                        b._highlight_points()
                finally:
                    delete(p.widget)


if __name__ == "__main__":
    unittest.main(verbosity=2)
