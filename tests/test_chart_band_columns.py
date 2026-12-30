# -*- coding: utf-8 -*-
"""对照数组和逐行区间带的缺口、动效、像素及读数。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Bands(unittest.TestCase):
    def build(self, rows, **style):
        w = ch.ChartWidget()
        w.resize(710,360)
        self.addCleanup(w.close)
        w.set_option({"animation":False, "xAxis":dict(type="value"), "series":[
            dict(type="rangeArea",name="带",data=rows,**style)]})
        w._layout_all()
        return w,w.series_renderers[0]

    def test_pair(self):
        from InstructionX_UIKit.charts.series_interval import _paired_span,_paired
        rng = np.random.default_rng(17)
        x = np.repeat(np.arange(173),rng.integers(1,36,size=173))*1.09 - 34
        a,b = rng.integers(0,20,size=(2,len(x)))
        for dpr in (1.,1.25,1.5,2.):
            for first,last in ((0,len(x)),(11,729),(0,2),(21,37)):
                indices = list(range(first,last))
                ref = _paired([int(x[i]*dpr) for i in indices],indices,a,b)
                self.assertEqual(_paired_span(x,first,last,a,b,dpr),tuple(ref))

    def test_matrix(self):
        from InstructionX_UIKit.charts.series_interval import RangeArea
        x = np.arange(12000,dtype=np.float64)
        rows = np.column_stack((x,np.sin(x*.01),6.+np.cos(x*.1)))
        rows[400,1] = rows[908,0] = rows[910,2] = np.nan
        rows[4001,2],rows[4002,1] = 80,-10
        w,a = self.build(rows)
        ref,b = self.build(rows.tolist())
        self.assertEqual(RangeArea.bounds(a.opt),RangeArea.bounds(b.opt))
        self.assertTrue(a._numeric)
        self.assertFalse(b._numeric)
        self.assertEqual(a._runs,b._runs)
        for i in (-1,0,400,908,909,910,4001,4002,12000):
            self.assertEqual(a._info(i),b._info(i))
        for progress in (.2,1.):
            ga,gb = a.geometry(progress),b.geometry(progress)
            self.assertEqual(len(ga.items),len(gb.items))
            for x,y in zip(ga.items,gb.items):
                self.assertEqual(x.path,y.path)
        self.assertEqual(w.export_image(),ref.export_image())
        for v in (w,ref):
            v.set_view_range(280.,2701.)
            v._layout_all()
        self.assertEqual(a._runs,b._runs)
        self.assertEqual(a.hit_test(a._coord.map_point(903,3)),b.hit_test(b._coord.map_point(903,3)))
        self.assertIsNone(a._nearest_value(a._coord,400))
        self.assertTrue(w.set_series_data("带",rows.tolist()))
        w._layout_all()
        self.assertFalse(a._numeric)
        self.assertEqual(a._info(909),b._info(909))

    def test_order(self):
        from InstructionX_UIKit.charts.series_interval import RangeArea
        a = np.array([[0,0,1],[1,-1,2],[np.nan,0,1],[0,0,1]],float)
        with self.assertRaisesRegex(ValueError,r"data\[3\]"):
            RangeArea.validate(dict(data=a),{})
        a[1,1] = 10
        with self.assertRaisesRegex(ValueError,r"data\[1\]"):
            RangeArea.validate(dict(data=a),{})
        x = np.array([[4,1,2],[1,2,3]],dtype=np.uint64)
        with self.assertRaisesRegex(ValueError,r"data\[1\]"):
            RangeArea.validate(dict(data=x),{})
        self.assertEqual(RangeArea.bounds(dict(data=np.full((8,3),np.nan))),[])

    def test_styles(self):
        a = np.array([[0,1,2],[1,2,4],[2,4,5]],dtype=np.uint32)
        style = dict(lineStyle={"type":"dashed"},upperLineStyle={"show":False})
        w,_ = self.build(a,**style)
        b,_ = self.build(a.tolist(),**style)
        self.assertEqual(w.export_image(),b.export_image())


if __name__ == "__main__":
    unittest.main(verbosity=2)
