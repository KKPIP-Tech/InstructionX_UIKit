# -*- coding: utf-8 -*-
"""散点的形状映射、分级色标和原始数据索引。"""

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

    def test_symbols_and_scale(self):
        cfg = dict(type="effectScatter",name="数据",data=[[1,4,0],[2,5,3],[3,9,8]],symbolSize=18,
                   symbol="diamond",itemStyle=dict(borderWidth=2,opacity=.5),
                   rippleEffect={"indices":[2]},
                   colorScale=dict(dimension=2,type="piecewise",levels=[2,5],min=0,max=10,show=True))
        w = self.view(dict(chartStyle={"preset":"analysis"},animation=False,series=[cfg]))
        r = w.series_renderers[0]
        self.assertTrue(enabled(r))
        g = geometry(r,1.)
        self.assertIsNotNone(g.margin)
        self.assertEqual(len(g.items),4)
        shapes = g.items[:3]
        self.assertEqual(len({s.fill.name() for s in shapes}),3)
        self.assertTrue(all(s.width==2 for s in shapes))
        self.assertEqual(shapes[0].path.elementCount(),5)
        self.assertAlmostEqual(shapes[0].fill.alphaF(),.5,places=4)
        self.assertGreater(len(_CanvasStyled(r)._scene.commands),8)
        self.assertFalse(w.export_image().isNull())
        w.update_series(0,dict(symbol="triangle"))
        self.assertEqual(geometry(w.series_renderers[0],1.).items[0].path.elementCount(),4)
        with self.assertRaisesRegex(ValueError,"symbol"):
            w.update_series(0,dict(symbol="坏符号"))
        with self.assertRaisesRegex(ValueError,"colorScale"):
            w.update_series(0,dict(colorScale=dict(dimension=-1)))

    def test_exact_queries(self):
        import numpy as np
        data = np.random.default_rng(71).random((720,2))
        data[5] = data[7] = [.5,.5]
        data[16,1] = np.nan
        w = self.view(dict(animation=False,chartStyle={"preset":"monitor"},brush={},
            series=[dict(type="scatter",data=data,symbol="circle",symbolSize=4)]))
        r = w.series_renderers[0]
        p = w.primary_coord().map_point(.5,.5)
        self.assertLess(len(list(r._dot_index.near(p))),len(data)//3)
        self.assertEqual(w.item_at(p)["sourceIndex"],5)
        out = []
        w.selection_changed.connect(out.append)
        w.set_brush_range((.23,.61),(.37,.71))
        expected = np.flatnonzero(((data>=(.23,.37)) & (data<=(.61,.71))).all(axis=1))
        self.assertEqual([d["sourceIndex"] for d in out[-1]["items"]],expected.tolist())
        w.set_series_data(0,[[.25,.25],[.26,.27]])
        w._layout_all()
        self.assertEqual(len(r._dots),2)
        self.assertTrue(all(d["index"]<2 for b in r._dot_index.bins.values() for d in b))

    def test_no_preset(self):
        w = self.view(dict(animation=False,series=[dict(type="scatter",symbol="外部配置",data=[[1,4]])]))
        r = w.series_renderers[0]
        self.assertFalse(enabled(r))
        self.assertIsNone(r._dot_index)


if __name__ == "__main__":
    unittest.main(verbosity=2)
