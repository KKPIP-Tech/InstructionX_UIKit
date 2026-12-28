# -*- coding: utf-8 -*-
"""阈值分色不跨缺口，末值单位、渐变和描边与导出一致。"""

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

    def test_breaks(self):
        w = self.view(dict(animation=False,chartStyle=dict(preset="analysis"),
            xAxis=dict(type="value",min=0,max=6),yAxis=dict(min=0,max=10),series=[
            dict(type="line",name="流量",unit="m",data=[[0,4],[1,9],[2,2],None,[4,1],[5,8],[6,4]],
                 symbol="triangle",lineStyle=dict(thresholds=[[3,"green"],[7,"red"]],width=3),
                 endLabel=dict(show=True,showName=True))]))
        r = w.series_renderers[0]
        g = geometry(r,1.)
        self.assertTrue(enabled(r))
        labels = [s.text for s in g.items if isinstance(s,Label)]
        self.assertEqual(labels,["流量  4 m"])
        paths = [s for s in g.items if isinstance(s,Shape) and s.stroke and s.width==3]
        self.assertEqual(len(paths),8)
        self.assertEqual({s.stroke.name() for s in paths},
                         {QColor("green").name(),QColor("red").name(),r.color().name()})
        c = w.primary_coord()
        for shape in paths:
            self.assertFalse(shape.path.boundingRect().contains(c.map_point(3,2)))
        self.assertAlmostEqual(paths[0].path.currentPosition().y(),c.map_point(1,7).y())
        self.assertTrue(_CanvasStyled(r)._scene.commands)
        self.assertFalse(w.export_image().isNull())
        w.update_series(0,dict(lineStyle=dict(width=0),symbolSize=0,endLabel=dict(show=False)))
        self.assertFalse(geometry(w.series_renderers[0],1.).items)
        with self.assertRaisesRegex(ValueError,"thresholds"):
            w.update_series(0,dict(lineStyle=dict(thresholds=[[7,"red"],[3,"green"]])))

    def test_steps_and_area(self):
        w = self.view(dict(animation=False,chartStyle=dict(preset="report"),
             series=[dict(type="line",data=[1,7,2,4,5],step="middle",showSymbol=False,
                          areaStyle=dict(gradient=[[0,"blue"],[1,"green"]]),
                          lineStyle=dict(type="dotted",opacity=.6,join="bevel",cap="butt"))]))
        r = w.series_renderers[0]
        area,stroke = geometry(r,1.).items
        self.assertEqual(stroke.join,"bevel")
        self.assertEqual(stroke.cap,"butt")
        self.assertAlmostEqual(stroke.stroke.alphaF(),.6,places=4)
        self.assertGreater(len(geometry(r,1.).canvas().commands),2)
        self.assertFalse(w.export_image().isNull())
        w.update_series(0,dict(step=None,smooth=True))
        self.assertFalse(w.export_image().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
