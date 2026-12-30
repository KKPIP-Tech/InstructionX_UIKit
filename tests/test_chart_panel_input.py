# -*- coding: utf-8 -*-
"""核对同轴和独立轴的框选、局部缩放、跨面板游标与取消。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QPointF
from InstructionX_UIKit.charts.canvas_components import build_tooltip_scene
from test_chart_panels import config
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Input(unittest.TestCase):
    def view(self,option):
        w=ch.ChartWidget()
        w.resize(880,620)
        self.addCleanup(w.close)
        w.set_option(option)
        w._layout_all()
        return w

    def test_scoped_brush(self):
        w=self.view(dict(config(),brush={},dataZoom=dict(type="inside")))
        a,b,c=w.coords
        brush=next(v for v in w.components if v.option_key=="brush")
        zoom=next(v for v in w.components if v.option_key=="dataZoom")
        for axis,value,label in ((a,611,"产量"),(b,51,"通过率"),(c,8,"能耗")):
            mid=axis.map_point(3,value)
            self.assertFalse(zoom.on_mouse_press(mid))
            self.assertTrue(brush.on_mouse_press(mid-QPointF(7,7)))
            self.assertTrue(brush.on_mouse_release(mid+QPointF(7,7)))
            self.assertEqual([v["series"] for v in brush.selected_items],[label])
            self.assertLess((brush._highlight_points()[0][0]-mid).manhattanLength(),1.e-5)
            self.assertEqual(brush._plot(),axis.plot)
        self.assertTrue(w.set_cursor(3))
        marks=list(w._links.markers(w))
        self.assertEqual(len(marks),2)
        self.assertEqual(marks[0][0].x(),marks[1][0].x())
        self.assertLess(marks[0][1].y(),marks[1][0].y())
        self.assertIsNotNone(build_tooltip_scene(w))
        self.assertTrue(w.set_cursor(None))
        self.assertEqual(list(w._links.markers(w)),[])
        for _ in range(5):
            zoom._wheel_zoom(120,c.plot.center())
        self.assertLess(len(c.x_axis.categories),7)
        self.assertEqual(a.x_axis.categories,c.x_axis.categories)

    def test_zoom_other(self):
        opt=dict(animation=False,grid=[{},{}],xAxis=[dict(gridIndex=i,type="value") for i in range(2)],
                 yAxis=[dict(gridIndex=i) for i in range(2)],
                 series=[dict(type="line",gridIndex=i,name=str(i),data=list(range(80))) for i in range(2)],
                 dataZoom=dict(type="inside",xAxisIndex=1,start=20,end=60))
        w=self.view(opt)
        a,b=w.coords
        zoom=next(v for v in w.components if v.option_key=="dataZoom")
        self.assertTrue(zoom._plot(a.plot.center()).isNull())
        self.assertFalse(zoom.on_mouse_press(a.plot.center()))
        self.assertTrue(zoom.on_mouse_press(b.plot.center()))
        self.assertTrue(zoom.on_mouse_release(b.plot.center()))
        old=a.x_axis.vmax
        zoom._wheel_zoom(120,b.plot.center())
        self.assertAlmostEqual(a.x_axis.vmax,old)
        self.assertLess(b.x_axis.vmax,b._full_x_range[1]*.6)
        saved=(zoom.start,zoom.end)
        self.assertTrue(w.set_view_range(5,25))
        w._layout_all()
        self.assertEqual(saved,(zoom.start,zoom.end))
        self.assertEqual(a.x_axis.vmax,25)


if __name__ == "__main__":
    unittest.main(verbosity=2)
