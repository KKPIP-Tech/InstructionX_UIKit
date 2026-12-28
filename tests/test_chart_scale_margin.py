# -*- coding: utf-8 -*-
"""验证数据与色标独立裁剪、分段和越界指示、密度分箱随窗口刷新。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.fields import filledContour,scalarField
from demo.chart_lab.atlas.analysis import hexbin
from InstructionX_UIKit.charts.primitives import Shape
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ScaleMargin(unittest.TestCase):
    def view(self,opt):
        w=ch.ChartWidget()
        w.resize(620,440)
        self.addCleanup(w.close)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_piecewise(self):
        w=self.view(filledContour(0))
        a=w._series[0]._geometry
        self.assertGreater(a.margin.plot.left(),a.plot.right())
        bar=a.margin.items[0]
        self.assertFalse(bar.smooth)
        colors={bar.image.pixel(0,i) for i in range(bar.image.height())}
        self.assertEqual(len(colors),8)
        self.assertEqual(len([c for c in a.canvas().commands if c[0]=="clip_rect"]),2)
        self.assertEqual(a.margin.items[-1].text,"°C")
        self.assertIsNone(w._series[0].hit_test(bar.rect.center()))

    def test_shared_width(self):
        opt=scalarField(0)
        opt["series"][0]["colorScale"].update(min=20,max=24)
        opt["series"].append(dict(opt["series"][0],name="重复场"))
        w=self.view(opt)
        a,b=w._series
        self.assertFalse(a._scale_band.intersects(b._scale_band))
        self.assertEqual(sum(isinstance(v,Shape) for v in a._geometry.margin.items),2)
        width=a._geometry.plot.width()
        w.set_series_visible(b.name,False)
        w._layout_all()
        self.assertIsNone(b._scale_band)
        self.assertGreater(a._geometry.plot.width(),width)

    def test_hex_resize(self):
        for fixed in (False,True):
            opt=hexbin(1)
            if fixed:
                opt["series"][0]["colorScale"]=dict(min=0,max=35)
            w=self.view(opt)
            for width in (240,1030):
                w.resize(width,412)
                w._layout_all(force=True)
                a=w._series[0]
                totals=[v["weight"] for _,v in a._hits]
                self.assertEqual(a._domain,(0,35) if fixed else (min(totals),max(totals)))
                self.assertEqual(sum(totals),3600)
            self.assertGreater(len(set(x.fill.name() for x in a._geometry.items)),10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
