# -*- coding: utf-8 -*-
"""用真实鼠标事件验证显示坐标中的曲线距离、提示、系列强调与公开拾取。"""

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
from InstructionX_UIKit.charts.anchors import point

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

    def test_many_lines(self):
        for trigger in ("axis", "item"):
            levels = list(range(10,61,2))
            w = self.view(tooltip=dict(trigger=trigger),chartStyle=dict(preset="analysis"),
                          xAxis=dict(type="value",min=0,max=10),yAxis=dict(min=0,max=120),
                          series=[dict(type="line",name=str(i),showSymbol=False,
                                       emphasis=dict(lineStyle=dict(width=3)),data=[[0,i],[10,i]]) for i in levels])
            c = w.primary_coord()
            for i in (2,18,9,24,0):
                y = levels[i]
                pos = c.map_point(7, y+.3)
                move(w,pos)
                self.assertEqual(w.item_at(pos)["seriesIndex"], i)
                self.assertEqual(w._interaction.hovered,i)
                self.assertEqual(w.tooltip._lines[w.tooltip._active_row or 0][-1], str(y))
                if trigger=="axis":
                    self.assertEqual(w.tooltip._marker_pos,c.map_point(10,y))
                    self.assertEqual(len(w.tooltip._lines),len(levels))
                    self.assertIn(str(y), " ".join(v[2] for v in w.tooltip._layout()[-1]))
            w.set_series_visible(str(levels[0]),False)
            move(w,pos)
            self.assertEqual(w.item_at(pos)["seriesIndex"],1)
            APP.sendEvent(w, QEvent(QEvent.Leave))
            self.assertIsNone(w._interaction.hovered)
            self.assertFalse(w.tooltip.active)

    def test_crossing_and_order(self):
        for flip in (True,False):
            lines = [dict(type="line",name=k,data=[[0,10-y],[10,y]]) for k,y in [("甲",9),("乙",1)]]
            w = self.view(tooltip=dict(trigger="axis"),series=lines[::-1] if flip else lines,
                          xAxis=dict(type="value",min=0,max=10),yAxis=dict(min=0,max=10))
            c = w.primary_coord()
            for x,y,name in [(4.92,4.94,"甲"),(5.08,4.94,"乙")]:
                pos = c.map_point(x,y)
                move(w,pos)
                self.assertEqual(w.item_at(pos)["series"], name)
                self.assertEqual(w.tooltip._lines[w.tooltip._active_row][1],name)

    def test_steps_and_holes(self):
        for step, x, y in [("start",1.,8.),("end",9.,2.),("middle",2.,2.),("middle",7.,8.)]:
            w = self.view(xAxis=dict(type="value",min=0,max=16),yAxis=dict(min=0,max=10),
                          series=[dict(type="line",step=step,data=[[0,2],[10,8],[12,None],[16,8]])])
            c = w.primary_coord()
            pos = c.map_point(x,y)
            move(w,pos)
            self.assertEqual(w.item_at(pos)["value"], y)
            self.assertIsNone(w.item_at(c.map_point(5,3 if step!="middle" else 9)))
            move(w,c.map_point(12,8))
            self.assertFalse(w.tooltip.active)

    def test_smooth(self):
        w = self.view(xAxis=dict(type="value"),yAxis=dict(min=0,max=13),
                      series=[dict(type="line",smooth=1.,data=[[0,1],[1,9],[2,9],[3,1]])])
        c = w.primary_coord()
        # 两个相邻峰值的切线给曲线中点抬高一个单位。
        pos = c.map_point(1.5,10)
        move(w,pos)
        self.assertEqual(w.item_at(pos)["value"],9)
        self.assertIsNone(w.item_at(c.map_point(1.5,9)))

    def test_duplicate_and_asynchronous(self):
        w = self.view(xAxis=dict(type="value", min=0, max=10),yAxis=dict(min=0,max=100),
                      tooltip=dict(trigger="axis"),
                      series=[dict(type="scatter",name="甲",data=[[5,15],[5,80]]),
                              dict(type="line",name="乙",data=[[5.03,65],[10,72]])])
        c = w.primary_coord()
        for x,y,caption in [(5,80,"甲"),(5,15,"甲"),(5.01,65,"乙")]:
            pos = c.map_point(x,y)
            move(w,pos)
            self.assertEqual([entry[1] for entry in w.tooltip._lines],[caption])
            self.assertEqual(w.tooltip._lines[0][2],str(y))

    def test_stacked_reverse(self):
        w = self.view(xAxis=dict(type="category",data=list("甲乙丙")),yAxis=dict(min=75,max=0),
                      tooltip=dict(trigger="axis"),series=[
                          dict(type="bar",name=str(v),data=[v]*3,stack="同组") for v in [20,30,15]])
        for i,h in enumerate((20,50,65)):
            center = w.series_renderers[i]._bars[1]["rect"].center()
            move(w,center)
            self.assertEqual(w.tooltip._active_row,i+1)
            self.assertEqual(w.tooltip._marker_pos,w.primary_coord().map_point(1,h))


if __name__ == "__main__":
    unittest.main(verbosity=2)
