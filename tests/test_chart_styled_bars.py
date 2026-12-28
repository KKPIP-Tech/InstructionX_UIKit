# -*- coding: utf-8 -*-
"""柱形共享几何与旧默认样式隔离。"""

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

    def test_percent(self):
        opt = percent_bar(["一","二","三","四"],{"甲":[4,2,-3,0],"乙":[1,8,-5,0]},label_min=22)
        for s in opt["series"]:
            s["itemStyle"] = {"radius":7,"negativeColor":"red","borderWidth":1}
        w = self.view(opt)
        a,b = w.series_renderers
        g = geometry(a,1.)
        self.assertEqual([t.text for t in g.items if isinstance(t,Label)],["80%","-38%"])
        shapes = [t for t in g.items if isinstance(t,Shape)]
        self.assertEqual(len(shapes),3)
        self.assertEqual(shapes[2].fill,QColor("red"))
        self.assertEqual(shapes[0].path.elementCount(),5)
        self.assertGreater(geometry(b,1.).items[0].path.elementCount(),5)
        self.assertIn("stroke_pen",[s[0] for s in _CanvasStyled(b)._scene.commands])
        self.assertEqual(w.item_at(a._bars[0]["rect"].center())["rawValue"],4)
        w.set_series_visible("乙",False)
        w._layout_all()
        self.assertGreater(geometry(a,1.).items[0].path.elementCount(),5)
        self.assertFalse(w.export_image().isNull())
        with self.assertRaisesRegex(ValueError,"negativeColor"):
            w.update_series(0,dict(itemStyle=dict(negativeColor="无效")))

    def test_horizontal(self):
        opt = dict(yAxis=dict(type="category",data=["甲","乙"]),xAxis=dict(min=-10,max=10),
                   chartStyle={"preset":"analysis"},animation=False,series=[
                   dict(type="bar",data=[5,-5],barWidth="50%",itemStyle={"radius":9,"opacity":.5})])
        w = self.view(opt)
        r = w.series_renderers[0]
        self.assertTrue(enabled(r))
        self.assertAlmostEqual(r._resolve_bar_width(60),30)
        first,second = geometry(r,1.).items
        for shape in (first,second):
            self.assertAlmostEqual(shape.fill.alphaF(),.5,places=4)
            rect = shape.path.boundingRect()
            left,right = rect.topLeft()+QPointF(1,1),rect.topRight()+QPointF(-1,1)
            self.assertEqual(shape.path.contains(left),shape is first)
            self.assertEqual(shape.path.contains(right),shape is second)
        del opt["chartStyle"]
        w.set_option(opt)
        self.assertFalse(enabled(w.series_renderers[0]))

    def test_symbols(self):
        w = self.view(dict(xAxis=dict(type="category",data=["甲","乙"]),animation=False,
            chartStyle={"preset":"analysis"},series=[dict(type="pictorialBar",symbolRepeat=True,
            symbol="circle",data=[5,-3],itemStyle={"negativeColor":"red","positiveColor":"gold"})]))
        g = geometry(w.series_renderers[0],1.)
        self.assertGreater(len(g.items),3)
        self.assertEqual({s.fill.name() for s in g.items},{QColor(c).name() for c in ("red","gold")})
        self.assertTrue(g.canvas().commands)


if __name__ == "__main__":
    unittest.main(verbosity=2)
