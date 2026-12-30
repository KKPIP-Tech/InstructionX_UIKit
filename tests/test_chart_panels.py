# -*- coding: utf-8 -*-
"""验证面板尺寸、共轴关系、次轴标线、原始配置与局部更新。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.canvas_static import build_static_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def config():
    return dict(chartStyle={"preset":"analysis"},animation=False,tooltip=dict(trigger="axis"),grid=[{},{}],
 xAxis=dict(type="category",data=list("ABCDEFG")),
 yAxis=[dict(name="产量",gridIndex=0),dict(name="通过率 %",min=0,max=100,gridIndex=0,position="right"),dict(name="能耗",gridIndex=1)],
 series=[dict(type="bar",name="产量",data=[310,410,520,611,760,842,923]),dict(type="line",name="通过率",data=[30,23,71,51,49,85,72],yAxisIndex=1,markLine=dict(data=[dict(yAxis=70)])),dict(type="line",name="能耗",data=[3.1,5.6,2.8,8,9,6,8],gridIndex=1,yAxisIndex=2)])


class Panels(unittest.TestCase):
    def view(self,opt):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(920,610)
        w.set_option(opt)
        w._layout_all()
        from PySide6.QtCore import Qt
        from tests.perf.qt_window_check import wait_for_scene
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        APP.processEvents()
        wait_for_scene(lambda: w.isVisible() and not w._resize_preview.active and (
                       APP.platformName() in ("offscreen","minimal") or w.windowHandle().isExposed()),
                       "图表窗口完成首帧布局")
        return w

    def test_pair(self):
        w=self.view(config())
        left,right,lower=w.coords
        self.assertEqual(left.plot,right.plot)
        self.assertFalse(left.plot.intersects(lower.plot))
        self.assertIs(left.x_axis,lower.x_axis)
        self.assertEqual(lower.plot.left(),left.plot.left())
        self.assertEqual(lower.plot.right(),left.plot.right())
        self.assertEqual(right.y_axis.vmax,100.)
        self.assertGreaterEqual(left.y_axis.vmax,923.)
        self.assertLess(lower.y_axis.vmax,20.)
        self.assertEqual(w.option(),config())
        self.assertIs(w.coord_for(w._series[1].opt),right)
        line=next(c for c in w.components if c.option_key=="markLine")
        self.assertIs(line._coord(),right)
        w._tooltip_axis(left.plot.center())
        self.assertEqual([item[-1] for item in w.tooltip._lines],["D","611","51"])
        w._tooltip_axis(lower.plot.center())
        self.assertEqual([item[-1] for item in w.tooltip._lines],["D","8"])
        commands=build_static_scene(w).commands
        self.assertEqual(sum(c[0]=="text" and c[1]=="D" for c in commands),2)
        self.assertIn("通过率 %",[c[1] for c in commands if c[0]=="text"])
        self.assertTrue(w.set_view_range(1,4))
        w._layout_all()
        for c in w.coords:
            self.assertEqual(c.x_axis.categories,list("BCDE"))
        self.assertFalse(w.grab().isNull())

    def test_stream_and_bounds(self):
        cfg=config()
        cfg["grid"]=[dict(top="0%",height="63%"),dict(top="66%",height="34%")]
        w=self.view(cfg)
        a,b,c=w.coords
        self.assertGreater(a.plot.height(),c.plot.height())
        self.assertTrue(w.set_stream_data([2134,12,90],"能耗"))
        self.assertGreaterEqual(c.y_axis.vmax,2134)
        self.assertEqual(b.y_axis.vmax,100)
        self.assertLess(a.y_axis.vmax,2134)
        self.assertEqual(w.option()["yAxis"],cfg["yAxis"])
        with self.assertRaisesRegex(ValueError,"yAxisIndex"):
            w.set_option(dict(cfg,series=[dict(type="line",yAxisIndex=3)]))
        with self.assertRaisesRegex(ValueError,"gridIndex"):
            w.set_option(dict(cfg,yAxis=[dict(gridIndex=3)]))
        self.assertEqual(len(w.coords),3)

    def test_ranges_and_stacks(self):
        cfg=dict(grid=[{},{}],xAxis=dict(type="value"),yAxis=[dict(gridIndex=0),dict(gridIndex=1,type="log")],
                 series=[dict(type="line",name="a",data=[[1,0],[8,2]]),
                         dict(type="line",name="b",data=[[0,.2],[9,9]],yAxisIndex=1)])
        w=self.view(cfg)
        a,b=w.coords
        self.assertIs(a.x_axis,b.x_axis)
        self.assertEqual(a._full_x_range,b._full_x_range)
        self.assertGreaterEqual(b.x_axis.vmax,9.)
        with self.assertRaisesRegex(ValueError,"正"):
            w.set_series_data("b",[[4.,-1.]])
        cfg=config()
        cfg["series"][0]["stack"]="x"
        cfg["series"][2].update(type="bar",stack="x")
        w.set_option(cfg)
        self.assertTrue(all(v["v0"]==0. for v in w._series[2]._bars))
        self.assertLess(w.coords[-1].y_axis.vmax,100.)


if __name__ == "__main__":
    unittest.main(verbosity=2)
