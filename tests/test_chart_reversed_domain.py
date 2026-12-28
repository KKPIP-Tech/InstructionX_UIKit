# -*- coding: utf-8 -*-
"""反向数值轴的滚动、游标、框选、缩放还原和几何下标核查。"""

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

    def test_data_zoom(self):
        a = self.view(dict(animation=False, xAxis=dict(type="value",min=50,max=0),
                           yAxis=dict(min=12,max=-1),brush={},
                           dataZoom=[dict(type="inside",start=20,end=80)],
                           series=[dict(type="line",data=np.arange(51.)%12,showSymbol=False)]))
        c = a.primary_coord()
        self.assertEqual((c.x_axis.vmin,c.x_axis.vmax),(40,10))
        zoom = next(b for b in a.components if b.option_key=="dataZoom")
        selections, changes = [],[]
        a.selection_changed.connect(selections.append)
        a.view_range_changed.connect(changes.append)
        self.assertTrue(a.set_view_range(5,30))
        self.assertTrue(a.set_cursor(23))
        self.assertFalse(a.set_cursor(52))
        self.assertTrue(a.set_brush_range((10,25),(2,6)))
        self.assertEqual([r["dataIndex"] for r in selections[0]["items"]],[14,15,16,17,18])
        self.assertEqual((c.x_axis.vmin,c.x_axis.vmax),(30,5))
        self.assertEqual((zoom.start, zoom.end),(40.,90.))
        self.assertEqual((changes[0]["start"],changes[0]["end"]),(5,30))
        s = a.export_data("visible")["series"][0]
        self.assertEqual(tuple(s["xRange"]),(5,30))
        self.assertEqual(s["sourceIndices"],list(range(5,31)))
        self.assertEqual(a._perf_snapshot()["series_geometry"][0]["visible_rows"],26)
        zoom.restore()
        a._layout_all()
        self.assertEqual((c.x_axis.vmin,c.x_axis.vmax),(40,10))
        self.assertEqual((changes[-1]["start"],changes[-1]["end"]),(10,40))

    def test_histogram_and_line(self):
        w = self.view(dict(animation=False, xAxis=dict(type="value",min=55,max=0),
                           yAxis=dict(min=60,max=0),
                           series=[dict(type="histogram",data=[[i,i+1,i+1] for i in range(55)]),
                                   dict(type="line",data=[[i,i] for i in range(55)])]))
        h,line = w.series_renderers
        self.assertTrue(w.set_view_range(9,27))
        w._layout_all()
        c = w.primary_coord()
        for i in range(9,27):
            pos = c.map_point(i,.5)
            self.assertEqual(h.hit_test(pos)["index"],i)
            self.assertEqual(line._nearest_value(c,i)["dataIndex"],i)
        self.assertEqual(c.map_point(0,0).y(),line._baseline_y(c))
        self.assertEqual(w.export_data("visible")["series"][1]["sourceIndices"],list(range(9,28)))

    def test_field_centers(self):
        z = np.arange(16.).reshape(4,4)
        v = self.view(dict(animation=False,xAxis=dict(type="value",min=3,max=1),
                      yAxis=dict(type="value",min=2,max=1),series=[
                      dict(type="scalarField",data=dict(values=z,x=np.arange(4),y=np.arange(4)))]))
        s = v.export_data("visible")["series"][0]
        np.testing.assert_array_equal(s["data"],[5,6,7,9,10,11])
        self.assertEqual(v._perf_snapshot()["series_geometry"][0]["visible_rows"],6)

    def test_dense_reverse(self):
        series = np.sin(np.arange(20_000)*.11)
        w = self.view(dict(animation=False, xAxis=dict(type="value",min=19_999,max=0),
                           yAxis=dict(min=1,max=-1),
                           series=[dict(type="line",data=series,showSymbol=False)]))
        self.assertTrue(w.set_view_range(1000,1080))
        w._layout_all()
        c = w.primary_coord()
        layer, = w.series_renderers
        data = layer._numeric_arrays(c,c.plot,direct=True)
        ids,ys,(x,y) = data
        self.assertEqual(ids.tolist(),list(range(999,1082)))
        for i,u,v in zip(ids,x,y):
            pos = c.map_point(i,series[i])
            self.assertAlmostEqual(pos.x(),u)
            self.assertAlmostEqual(pos.y(),v)


if __name__ == "__main__":
    unittest.main(verbosity=2)
