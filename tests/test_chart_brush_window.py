# -*- coding: utf-8 -*-
"""核对隐式行号在类目缩放、断点、更新与闭区间端点的原始选择。"""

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

    def test_reference(self):
        from InstructionX_UIKit.charts.selection import within
        from PySide6.QtCore import QRectF
        from InstructionX_UIKit.charts.data import NumericBuffer
        for kind in ("category","value"):
            rng = np.random.default_rng(215)
            data = rng.normal(0.,.6,8200)
            data[201:204] = [np.nan, np.inf, -np.inf]
            data[512:520] = [1.,-.49,0.,1.,0.,-.2,.1,.8]
            w = self.view(dict(brush={},animation=False,
                    xAxis=dict(type=kind), yAxis=dict(type="value",min=-1,max=1),
                    series=[dict(name="a",type="line",showSymbol=False,data=data)]))
            r = w.series_renderers[0]
            self.assertIsInstance(r.data_view(),NumericBuffer)
            for zoomed in (False,True):
                if zoomed:
                    w.set_view_range(197,630)
                    w._layout_all()
                c = w.primary_coord()
                p = c.plot
                rows = [(i,c.map_point(i,float(value))) for i,value in enumerate(data)
                        if np.isfinite(value)]
                for x0,x1,y0,y1 in ((0,8199,-1,1),(200,206,-.95,.95),(512,519,-.49,1),
                                    (495,570,-.21,.01),(599,4112,-.8,.39)):
                    rect = QRectF(c.map_point(x0,y1), c.map_point(x1,y0)).normalized().intersected(p)
                    expect = [dict(series="a",dataIndex=i,x=i,value=float(data[i]))
                              for i,point in rows if rect.contains(point) and p.contains(point)]
                    self.assertEqual(within(r,rect),expect,(kind,zoomed,x0))
                if kind=="category":
                    self.assertTrue(w.set_brush_range((512,519)))
                    self.assertEqual([item["dataIndex"] for item in next(
                        comp for comp in w.components if hasattr(comp,"selected_items")).selected_items],
                        list(range(512,520)))

    def test_visible_domain(self):
        from InstructionX_UIKit.charts.interact import BrushComponent
        data = np.arange(20_000,dtype=float)
        view = self.view(dict(brush={},animation=False, xAxis=dict(type="value"),
                yAxis=dict(min=0,max=40000),series=[dict(type="line",data=data)]))
        self.assertTrue(view.set_brush_range((102,112)))
        brush = next(c for c in view.components if isinstance(c,BrushComponent))
        self.assertEqual([s["dataIndex"] for s in brush.selected_items],list(range(102,113)))
        view.append_series_data(0,[20_000.,20_001.],sequence=1,capacity=20_000)
        view._layout_all()
        self.assertEqual([s["value"] for s in brush.selected_items],list(range(104,115)))
        self.assertEqual(brush._domain, ((102,112),None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
