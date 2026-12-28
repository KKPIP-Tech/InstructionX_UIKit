# -*- coding: utf-8 -*-
"""验证路线方向、多段命中、原始编号与计时器归属。"""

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
from InstructionX_UIKit.charts import anchors
from InstructionX_UIKit.charts.routes import at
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

    def spec(self):
        return dict(chartStyle=dict(preset="analysis"),animation=False,
                    xAxis=dict(type="value",min=0,max=100),yAxis=dict(type="value",min=0,max=75))

    def test_data_clock(self):
        row = dict(id=123,name="甲",coords=[[10,50],[85,50]],value=2,phase=.42)
        line = dict(type="lines",name="送",data=[{},row],symbol=["circle","arrow"],
                    symbolSize=[6,15],endLabel=dict(show=True),lineStyle=dict(curveness=.5),
                    trailEffect=dict(clock="data",show=True))
        sample = dict(id=1,value=[40,35],phase=.25)
        dot = dict(type="effectScatter",name="站",data=[sample],rippleEffect=dict(clock="data",scale=3))
        w = self.view(dict(**self.spec(),series=[line,dot]))
        r,s = w.series_renderers
        for layer in (r,s):
            self.assertTrue(enabled(layer))
            self.assertIsNone(layer._timer)
            self.assertTrue(geometry(layer,1.).canvas().commands)
        self.assertEqual(len(geometry(s,1.).items),2)
        self.assertEqual(geometry(r,1.).items[-1].text,"甲")
        seg = r._segments[0]
        point = at(seg,.5)
        self.assertEqual(r.hit_test(point)["dataIndex"],1)
        self.assertEqual(r.hit_test(point)["id"],123)
        self.assertIsNone(r.hit_test((seg["p0"]+seg["p1"])*.5))
        self.assertAlmostEqual(anchors.point(r,0)["pos"].y(),point.y())
        a = w.export_image()
        self.assertTrue(w.submit_frame({"送":[dict(row,phase=.6)],"站":[dict(sample,phase=.7)]},
                                       sequence=7,timestamp_ns=7))
        self.assertNotEqual(w.export_image(),a)
        for layer in w.series_renderers:
            self.assertIsNone(layer._timer)

    def test_polyline(self):
        line = dict(type="lines",polyline=True,lineStyle=dict(type="dashed"),
                    data=[dict(coords=[[10,10],[50,10],[50,50]],name="乙",value=7)])
        w = self.view(dict(**self.spec(),series=[line]))
        r = w.series_renderers[0]
        mid = r._segments[0]["points"][1]
        self.assertEqual(r.hit_test(mid)["value"],7)
        point = at(r._segments[0],.95)
        self.assertAlmostEqual(point.x(),mid.x())
        self.assertLess(point.y(),mid.y())
        self.assertTrue(geometry(r,1.).canvas().commands)
        for key,bad in [("symbol",["arrow"]),("symbol","?"),("symbolSize",[-1,7]),
                        ("trailEffect",dict(clock="auto"))]:
            with self.assertRaises(ValueError):
                w.set_option(dict(**self.spec(),series=[dict(line,**{key:bad})]))

    def test_legacy(self):
        opt = self.spec()
        opt.pop("chartStyle")
        for kind in ("effectScatter","lines"):
            eff = dict(show=True,period=3.)
            w = self.view(dict(**opt,series=[dict(type=kind,data=[],rippleEffect=eff,trailEffect=eff)]))
            r = w.series_renderers[0]
            self.assertFalse(enabled(r))
            self.assertIsNotNone(r._timer)
            w.on_ui_deactivated()
            self.assertFalse(r._timer.isActive())


if __name__ == "__main__":
    unittest.main(verbosity=2)
