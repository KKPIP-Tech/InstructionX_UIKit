# -*- coding: utf-8 -*-
"""对照反向价格、成交量和蜂群的可见域、原始编号及命中。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import T
import numpy as np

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

    def test_price_quantity(self):
        for n in (27,103,1703):
            p,q = t.price_volume(list(map(str,range(n))),[[2.,5.,1.,8.]]*n,[9.]*n,names=("甲","乙"))
            for index,opt in enumerate((p,q)):
                ymax = 12 if not index else 12*max(1,n/100)
                opt.update(xAxis=dict(type="value",min=n-.5,max=-.5),
                           yAxis=dict(type="value",min=ymax,max=0))
                w = self.view(opt)
                r, = w.series_renderers
                self.assertEqual(sum(part["end"]-part["index"] for part in r._quote_groups),n)
                for i,part in enumerate(r._quote_groups):
                    self.assertGreater(part["band"],0)
                    v = part["value"]*.8 if index else 7.5
                    pos = r._coord.map_point((part["index"]+part["end"]-1)*.5,v)
                    self.assertEqual(r.hit_test(pos)["sourceRange"],(part["index"],part["end"]))
                    if n < 64 and not index:
                        shapes = r._geometry.items[3*i:3*i+3]
                        self.assertEqual(len(shapes),3)
                        self.assertTrue(shapes[0].path.boundingRect().bottom()>pos.y())
                        self.assertTrue(shapes[1].path.boundingRect().bottom()<pos.y())

    def test_volume(self):
        w = self.view(dict(animation=False,xAxis=dict(type="value",min=16,max=0),
                           yAxis=dict(type="value",min=7,max=5),series=[
                        dict(type="volumeProfile",data=[[4,5,2,4],[5,6,5,8],[6,7,4,1]])]))
        r, = w.series_renderers
        self.assertEqual((r.total,r.peak),(18,13))
        buy,sell = r._geometry.items[:2]
        self.assertTrue(buy.path.contains(r._coord.map_point(2.,5.5)))
        self.assertTrue(sell.path.contains(r._coord.map_point(9.,5.5)))
        self.assertEqual(w.item_at(r._coord.map_point(1.,6.5))["sourceIndices"],[2])
        self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"],[1,2])

    def test_swarm(self):
        w = self.view(dict(animation=False, xAxis=dict(type="category",data=["A"]),
                           yAxis=dict(min=4,max=1),
                           series=[dict(type="beeswarm",data=[["A",v] for v in (0,2,3,5)])]))
        r, = w.series_renderers
        self.assertEqual([i["value"] for i in r._points],[2,3])
        self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"],[1,2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
