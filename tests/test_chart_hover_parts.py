# -*- coding: utf-8 -*-
"""标注优先级、色带方向、图例、时间轴及工具按钮的可重复悬停验证。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas import accessories as examples
from demo.chart_lab.atlas.fields import filledContour,scalarField
from InstructionX_UIKit.charts.canvas_components import build_tooltip_scene

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def move(w, pos):
    APP.sendEvent(w, QMouseEvent(QEvent.MouseMove, pos, pos, Qt.NoButton, Qt.NoButton, Qt.NoModifier))


class Hover(unittest.TestCase):
    def view(self, **option):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(884, 508)
        option["animation"] = False
        w.set_option(option)
        w._layout_all()
        return w


    def component(self, w, key):
        return next(c for c in w.components if c.option_key == key)

    def test_mark(self):
        w = self.view(**examples.markPoint(0))
        for mark in self.component(w,"markPoint")._marks:
            p = mark["box"].center()
            move(w,p)
            self.assertIn(mark["text"],w.tooltip._lines[0][1])
            self.assertEqual(w.tooltip._marker_pos,mark["pos"])
            self.assertEqual(w.item_at(p)["dataIndex"],mark["dataIndex"])
        w = self.view(**examples.markArea(0))
        move(w,w.primary_coord().map_point(3,100))
        self.assertIn("4月", str(w.tooltip._lines))
        self.assertIn("活动期", str(w.tooltip._lines))
        self.assertIn("3月 – 6月", str(w.tooltip._lines))
        move(w,w.primary_coord().map_point(9,100))
        self.assertNotIn("活动期", str(w.tooltip._lines))

    def test_line(self):
        w = self.view(**examples.markLine(0))
        for i in (3,7):
            move(w,w.primary_coord().map_point(i,75))
            rows = w.tooltip._lines
            actual = w.option()["series"][0]["data"][i]
            self.assertIn(chr(ord("A")+i)+" 线",str(rows))
            self.assertIn("目标",str(rows))
            self.assertIn(f"{actual-75:+.2f}", rows[-1][-1])
        w = self.view(chartStyle=dict(preset="analysis"),xAxis=dict(type="value"),
                      yAxis=dict(min=0,max=100), series=[dict(type="scatter",chartMode="samples",
                      data=[dict(value=[5,50.2],accent=True)],markLine=dict(data=[dict(name="上界",yAxis=50)]))])
        p = w.primary_coord().map_point(5,50.2)
        move(w,p)
        self.assertEqual(w.tooltip._lines[0][0],w.item_at(p)["color"])
        self.assertIn("50.2",str(w.tooltip._lines[0]))
        self.assertIn("上界",str(w.tooltip._lines[1]))

    def test_scale(self):
        for vertical in (True,False):
            o = examples.visualMap(0)
            o["visualMap"]["orient"] = "vertical" if vertical else "horizontal"
            w = self.view(**o)
            vm = self.component(w, "visualMap")
            bar = vm._bar
            for u in (.2,.5,.8):
                p = (bar.bottomLeft()+QPointF(bar.width()/2,-bar.height()*u) if vertical else
                     bar.topLeft()+QPointF(bar.width()*u,bar.height()/2))
                move(w,p)
                self.assertFalse(w.tooltip._crosshair)
                self.assertIsNotNone(w.tooltip._outline)
                color = w.tooltip._lines[0][0]
                wanted = vm.map_color(u*140)
                self.assertLessEqual(max(abs(a-b) for a,b in zip(color.getRgb(),wanted.getRgb())),1)
                delta = 5*140/(bar.height() if vertical else bar.width())
                n = sum(abs(row[2]-u*140)<=delta for row in o["series"][0]["data"] if row[2] is not None)
                self.assertEqual(w.tooltip._outline.elementCount(),5*(n+1))
                self.assertIsNotNone(build_tooltip_scene(w))
            APP.sendEvent(w,QEvent(QEvent.Leave))
            self.assertIsNone(w.tooltip._outline)
            self.assertIsNone(build_tooltip_scene(w))

    def test_field_scale(self):
        for build,kind in ((filledContour,"piecewise"),(scalarField,"linear"),(scalarField,"log")):
            option = build(0)
            if kind=="log":
                option["series"][0]["colorScale"].update(min=1,max=100,type="log")
            w = self.view(**option)
            r, = w.series_renderers
            pos = r._geometry.margin.items[0].rect.center()
            move(w,pos)
            self.assertFalse(w.tooltip._crosshair)
            self.assertIn("°C",w.tooltip._lines[0][-1])
            if kind=="log":
                self.assertIn("10 °C",w.tooltip._lines[0][-1])
            self.assertIsNone(w.item_at(pos))

    def test_controls(self):
        w = self.view(**examples.legend(0))
        for i,box in enumerate(w.legend._item_rects):
            move(w,box.center())
            color,_,name = w.tooltip._lines[0]
            self.assertEqual(name,w.series_renderers[i].name)
            self.assertEqual(color,w.legend._item_color(name))
        w = self.view(**examples.timeline(0))
        timeline = self.component(w,"timeline")
        for label,p in zip(timeline.labels,timeline._node_pts):
            move(w,p)
            self.assertEqual(w.tooltip._lines[0][-1],label)
            self.assertFalse(w.tooltip._crosshair)
        self.assertEqual(timeline.current,0)
        w = self.view(**examples.toolbox(0))
        toolbox = self.component(w,"toolbox")
        titles = set()
        for name,box in toolbox._buttons:
            move(w,box.center())
            titles.add(w.tooltip._lines[0][-1])
            self.assertFalse(w.tooltip._crosshair)
        self.assertEqual(len(titles),3)
        self.assertIsNone(toolbox.last_saved)
        w = self.view(**examples.dataZoom(0))
        move(w,self.component(w,"dataZoom")._track.center())
        self.assertIn("%",w.tooltip._lines[0][-1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
