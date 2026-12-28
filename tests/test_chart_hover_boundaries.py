# -*- coding: utf-8 -*-
"""悬停时分别验证方位、单轴偏移、相邻柱边界和统计图细线。"""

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

    def test_polar(self):
        from demo.chart_lab.atlas.accessories import polar
        opt = polar(0)
        opt["series"][1]["data"].reverse()
        w = self.view(**opt)
        c = w.primary_coord()
        for i, name in enumerate(opt["angleAxis"]["data"]):
            values = [dict(s["data"])[name] for s in opt["series"]]
            for j, value in enumerate(values):
                pos = c.map_point(i,value)
                move(w, pos)
                self.assertEqual([t[1] for t in w.tooltip._lines], ["","夏季","冬季"])
                self.assertEqual(w.tooltip._lines[0][-1],name)
                self.assertEqual(w.tooltip._active_row,j+1)
                self.assertEqual(w.tooltip._marker_pos,pos)
                self.assertAlmostEqual(float(w.tooltip._lines[j+1][2].rstrip("%")),value,places=2)
        move(w, c.map_point(0,30) - QPointF(0,9))
        self.assertFalse(w.tooltip.active)

    def test_single(self):
        rows = [dict(type="scatter",coordinateSystem="singleAxis",name=name,
                     offset=offset,data=[1,0,2]) for name,offset in (("甲", -16), ("乙", 16))]
        w = self.view(singleAxis=dict(min=-1,max=3), series=rows, tooltip=dict(trigger="axis"))
        for layer in w._series:
            for i,value in enumerate((1,0,2)):
                pos = point(layer,i)["pos"]
                move(w,pos+QPointF(2,1))
                self.assertEqual(w.tooltip._lines[0][1:], (layer.name,str(value)))
                self.assertEqual(w.tooltip._marker_pos, pos)
                self.assertEqual(w.item_at(pos)["dataIndex"],i)

    def test_bar(self):
        for extra in (dict(stack="合并"),dict(barWidth=1)):
            for horizontal in (True,False):
                category = dict(type="category",data=["甲"])
                numeric = dict(type="value",min=0,max=100)
                w = self.view(xAxis=numeric if horizontal else category,
                              yAxis=category if horizontal else numeric,
                              series=[dict(type="bar",name=n,data=[v],**extra)
                                      for n,v in (("一",41),("二",32))])
                for i,r in enumerate(w._series):
                    rect = r._bars[0]["rect"]
                    pos = rect.center()
                    if horizontal == ("stack" in extra):
                        pos.setX(rect.left()+.3 if i else rect.right()-.3)
                    elif horizontal:
                        pos.setY(rect.top()+.3 if i else rect.bottom()-.3)
                    else:
                        pos.setY(rect.bottom()-.3 if i else rect.top()+.3)
                    move(w,pos)
                    self.assertEqual(w.item_at(pos)["series"],r.name)
                    self.assertIn(r.name,w.tooltip._lines[0][1])
                    self.assertEqual(w.tooltip._lines[0][2],str((41,32)[i]))

    def test_pictorial(self):
        for horizontal in (True,False):
            for style in ({},{"chartStyle":"analysis"}):
                category = dict(type="category",data=["甲"])
                numeric = dict(type="value",min=0,max=100)
                w = self.view(**style,xAxis=numeric if horizontal else category,
                              yAxis=category if horizontal else numeric,
                              series=[dict(type="pictorialBar",name=n,data=[v],stack="同槽",
                                           symbolRepeat=rep,itemStyle=dict(opacity=.9))
                                      for n,v,rep in (("甲",41,3),("乙",32,True),("丙",54,False))])
                for i,r in enumerate(w._series):
                    pos = point(r,0)["pos"]
                    move(w,pos)
                    self.assertEqual(w.item_at(pos)["series"],r.name)
                    self.assertIn(r.name,w.tooltip._lines[0][1])
                    move(w,pos+(QPointF(0,22) if horizontal else QPointF(22,0)))
                    self.assertFalse(w.tooltip.active)
                self.assertEqual(len({r._bars[0]["center"] for r in w._series}),3)

    def test_clipped(self):
        for trigger in ("item","axis"):
            w = self.view(xAxis=dict(type="value",min=0,max=1),yAxis=dict(min=0,max=1),
                          series=[dict(type="line",name="穿过",data=[[-1,-1],[2,2]]),
                                  dict(type="line",name="右侧",data=[[1.001,0],[1.001,1]])],
                          tooltip=dict(trigger=trigger))
            c = w.primary_coord()
            for i,x in enumerate((.22,.78)):
                pos = c.map_point(x,x)
                move(w,pos)
                self.assertEqual(w.item_at(pos)["dataIndex"],i)
                self.assertEqual(w.tooltip._lines[-1][-1],str((-1,2)[i]))
                self.assertLess((w.tooltip._marker_pos-pos).manhattanLength(),.001)
            self.assertIsNone(w.item_at(c.map_point(.999,.5)))

    def test_whisker(self):
        for kind,data in (("candlestick",[4,6,1,9]), ("boxplot",[1,4,5,6,9])):
            for style in ({}, {"chartStyle":"analysis"}):
                w = self.view(**style, xAxis=dict(type="category",data=["甲"]),
                              yAxis=dict(min=0,max=10),
                              series=[dict(type=kind,name="A",barWidth=50,data=[data])])
                c = w.primary_coord()
                for level,offset,expected in ((5,16,True),(8,16,False),(8,.5,True),
                                               (9,10,kind=="boxplot")):
                    pos = c.map_point(0,level)+QPointF(offset,0)
                    move(w,pos)
                    self.assertEqual(bool(w.item_at(pos)),expected)
                    self.assertEqual(w.tooltip.active,expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
