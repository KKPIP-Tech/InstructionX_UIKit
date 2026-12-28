# -*- coding: utf-8 -*-
"""验证视窗、分箱、反向网格与数据归属。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.player import Player
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ExportData(unittest.TestCase):
    def setUp(self):
        self.w = ch.ChartWidget()
        self.w.resize(700,408)
        self.addCleanup(self.w.close)

    def test_indices_and_revision(self):
        w = self.w
        w.set_option(dict(xAxis={"type":"value"},yAxis={"min":0,"max":10},animation=False,
                          series=[dict(type="line",name="s",data=[[i,q] for i,q in enumerate([5,6,22,None,4])])]))
        self.assertTrue(w.set_view_range(1,3))
        self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"],[1,3])
        z = w.export_data("summary")["series"][0]
        self.assertEqual((z["count"],z["validCount"],z["minimum"],z["maximum"]),(2,1,6,6))
        a = w.export_data(series="s")
        a["series"][0]["data"][0][1] = -1
        self.assertEqual(w.export_data()["series"][0]["data"][0][1],5)
        self.assertTrue(w.append_series_data("s", [[6,3]], sequence=2, capacity=4))
        self.assertEqual(w.export_data()["series"][0]["sourceOffset"],2)
        self.assertEqual(w.export_data()["series"][0]["revision"],w.data_status()["revisions"][0])
        w.set_series_visible("s", False)
        self.assertFalse(w.export_data("visible")["series"])
        self.assertFalse(w.export_data()["series"][0]["visible"])
        with self.assertRaises(KeyError):
            w.export_data(series="unknown")
        with self.assertRaises(ValueError):
            w.export_data("screen")

    def test_descending_mask(self):
        w = self.w
        w.set_option(dict(xAxis={"type":"value"},animation=False,series=[
            dict(type="scalarField",name="a",data=dict(x=[3,2,1],y=[0,1],values=[[1,2,3],[4,5,6]],
                                                     mask=[[1,0,0],[0,0,0]])),
            dict(type="contour",fieldRef="a",levels=[2,4])]))
        self.assertTrue(w.set_view_range(2,3))
        for s in w.export_data("visible")["series"]:
            self.assertEqual(s["sourceSeriesIndex"],0)
            np.testing.assert_array_equal(s["sourceIndices"],[[0,0],[0,1],[1,0],[1,1]])
            np.testing.assert_array_equal(s["data"],[1,2,4,5])
            np.testing.assert_array_equal(s["valid"],[False, True, True, True])
            self.assertEqual(tuple(s["coordinates"][0]),(3.,0.))
        z = w.export_data("summary")["series"][0]
        self.assertEqual((z["count"],z["validCount"],z["minimum"],z["maximum"]),(4,3,2,5))

    def test_statistical_bins(self):
        w = self.w
        w.set_option(dict(animation=False,xAxis=dict(type="value",min=0,max=4),
                          series=[dict(type="histogram",binMode="samples",edges=[0,1,2],data=[0,.5,1,2,3])]))
        self.assertEqual([g["count"] for g in w.export_data("summary")["series"][0]["data"]],[2,2])
        self.assertEqual(w.export_data("visible")["series"][0]["data"],[0,.5,1,2])
        w.set_option(dict(animation=False,xAxis=dict(type="value",min=0,max=3),yAxis=dict(min=0,max=3),
                          series=[dict(type="hexbin",data=np.array([[1,1,2],[1,1,3],[2,2,6],[9,7,2]]))]))
        s = w.export_data("summary")["series"][0]
        self.assertEqual(sum(g["weight"] for g in s["data"]),11)
        self.assertEqual(sorted(i for g in s["data"] for i in g["sourceIndices"]),[0,1,2])
        self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"],[0,1,2])

    def test_atlas(self):
        for e in ENTRIES[24:]:
            with self.subTest(entry=e.key):
                p=Player(e)
                try:
                    self.assertTrue(p.advance(steps=2))
                    for c in p.views:
                        c.resize(870,460)
                        for scope in ("raw","visible","summary"):
                            snapshot=c.export_data(scope)
                            self.assertTrue(snapshot["series"])
                            self.assertEqual(snapshot["generation"],c.data_status()["generation"])
                finally:
                    p.widget.close()
                    p.widget.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)


if __name__ == "__main__":
    unittest.main(verbosity=2)
