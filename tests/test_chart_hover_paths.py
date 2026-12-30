# -*- coding: utf-8 -*-
"""轨迹与重叠点的独立几何反例，预期结果从输入坐标取得。"""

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
from InstructionX_UIKit.charts import templates as t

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


    def test_outside_snap_radius(self):
        for reverse in (True,False):
            series = [dict(name="斜",type="line",data=[[0,0],[10,10]]),
                      dict(name="平",type="line",data=[[0,3],[10,3]])]
            w = self.view(xAxis=dict(type="value",min=0,max=10),yAxis=dict(min=0,max=10),
                          series=series[::-1] if reverse else series,tooltip=dict(trigger="axis"))
            p = w.primary_coord().map_point(4.8,5.5)
            move(w,p)
            self.assertIsNone(w.item_at(p))
            self.assertEqual(w.tooltip._lines[w.tooltip._active_row][1],"斜")

    def test_single(self):
        w = self.view(chartStyle=dict(preset="analysis"),singleAxis=dict(min=0,max=100),
                      series=[dict(name=name, type="scatter", coordinateSystem="singleAxis",
                                   data=[72],offset=y) for name,y in (("上",-18),("下",18))])
        center = w.primary_coord().map_point(72)
        self.assertIsNone(w.item_at(center))
        for i,label in enumerate(("上","下")):
            p = center+QPointF(0,36*i-18)
            move(w,p)
            self.assertEqual(w.tooltip._lines[0][1],label)
            self.assertEqual(point(w.series_renderers[i],0)["pos"],p)

    def test_smith(self):
        w = self.view(**t.smith([[1,25,0],[2,25,50],None,[11,125,0]],reference=50,
                                name="负载",frequency_unit="MHz"))
        a,b,c = [w.project(v) for v in (25,25+50j,125)]
        p = a*.65+b*.35
        move(w,p)
        self.assertEqual(w.item_at(p)["dataIndex"],0)
        self.assertIn("MHz",w.tooltip._lines[0][-1])
        move(w,(b+c)*.5)
        self.assertFalse(w.tooltip.active)

    def test_overlap(self):
        w = self.view(**t.ternary([dict(value=[60,25,15],group=1),
                                   dict(value=[60,25.5,14.5],group=2)],vertices=list("ABC"),symbolSize=18))
        for i in (0,1):
            p = w.project([60,25+i*.5,15-i*.5])
            move(w,p)
            self.assertEqual(w.item_at(p)["dataIndex"],i)
            self.assertEqual(w.tooltip._lines[0][0],w.palette()[i+1])

    def test_trails(self):
        for kind in ("particleTrace","streamline"):
            for n in (2,42):
                data = []
                for k, y in enumerate((5.,5.04)):
                    pts = [[1.+8*i/(n-1), y, 1.+k] for i in range(n)]
                    if kind=="streamline":
                        data.append(dict(id=str(k),points=pts))
                    else:
                        data.extend([[k,i,x,y] for i,(x,y,_) in enumerate(pts)])
                w = self.view(xAxis=dict(type="value",min=0,max=10),yAxis=dict(min=0,max=10),
                              series=[dict(type=kind,data=data)])
                for k,y in enumerate((5.005,5.035)):
                    p = w.primary_coord().map_point(5,y)
                    move(w,p)
                    hit = w.item_at(p)
                    self.assertEqual(str(hit.get("id",hit.get("particleId"))),str(k))
                    self.assertEqual(w.tooltip._lines[0][0],hit["color"])

    def test_host_label(self):
        for kind in ("scatter","line","effectScatter","bar"):
            w = self.view(xAxis=dict(type="category",data=["a"]),
                          series=[dict(name="一组",type=kind,data=[dict(name="编号一", value=20)])])
            p = point(w.series_renderers[0],0)["pos"]
            move(w,p)
            self.assertIn("编号一", w.tooltip._lines[0][1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
