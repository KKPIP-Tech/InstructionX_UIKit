# -*- coding: utf-8 -*-
"""独立图的坐标联动、事件合并和对象销毁。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.links import ChartLink
from shiboken6 import delete, isValid
from PySide6.QtTest import QTest
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Group(unittest.TestCase):
    def make(self,width=681,step=1,axis=None,**kw):
        w = ch.ChartWidget()
        w.resize(width,345)
        self.addCleanup(lambda: w.close() if isValid(w) else None)
        axis = axis or dict(type="value",min=0,max=10)
        if axis["type"]=="category":
            data = list(range(len(axis["data"])))
        else:
            data = [[i,i] for i in range(0,11,step)]
        w.set_option(dict(brush={},animation=False,xAxis=axis,series=[dict(type="line",data=data)],**kw))
        w._layout_all()
        return w

    def test_three_way(self):
        a,b,c = self.make(),self.make(371,2),self.make(849,3)
        group = ChartLink(a,b,c)
        self.assertFalse(group.add(a))
        status = []
        origin = object()
        b.cursor_changed.connect(status.append)
        for i in range(7):
            a.set_cursor(i,origin=origin)
        self.assertEqual(status,[])
        group.flush()
        self.assertEqual(status,[dict(x=6,origin=origin)])
        self.assertEqual(c._links.cursor,6)
        for w in (a,b,c):
            p = w.primary_coord().plot
            self.assertAlmostEqual(w._links.marker(w)[0].x(),p.left()+p.width()*.6)
        a.set_cursor(7)
        a.set_cursor(None)
        self.assertIsNone(b._links.cursor)
        self.assertEqual(len(status),2)
        c.set_view_range(2,9)
        self.assertEqual(a._links.bounds,(2,9))
        self.assertEqual(b._links.bounds,(2,9))
        events = []
        b.selection_changed.connect(events.append)
        a.set_brush_range((3,7),(3,5),origin=origin)
        self.assertIs(events[-1]["origin"],origin)
        self.assertEqual(events[-1]["domain"],((3,7),None))
        self.assertEqual([item["x"] for item in events[-1]["items"]],[4,6])
        a.set_brush_range()
        self.assertFalse(events[-1]["items"])
        self.assertEqual(len(events),2)
        c.set_cursor(3)
        QTest.qWait(40)
        self.assertEqual(a._links.cursor,3)
        delete(c)
        self.assertIsNone(a._links.cursor)
        self.assertIsNone(b._links.cursor)
        self.assertEqual(group.views(),(a,b))
        a.set_cursor(6)
        delete(a)
        group.flush()
        self.assertIsNone(b._links.cursor)
        group.clear()
        self.assertFalse(b._links.follow)
        self.assertFalse(group.views())

    def test_axes(self):
        a,b = self.make(),self.make(463,2)
        c = self.make(axis=dict(type="time",min=0,max=10))
        d = self.make(axis=dict(type="value",min=0,max=4))
        group = ChartLink(a,b,c,d,interval=0,brush="xy")
        a.set_cursor(2)
        self.assertEqual(d._links.cursor,2)
        a.set_cursor(9)
        self.assertIsNone(c._links.cursor)
        self.assertIsNone(d._links.cursor)
        events = []
        b.selection_changed.connect(events.append)
        a.set_brush_range((3,7),(3,5))
        self.assertEqual([item["x"] for item in events[-1]["items"]],[4])
        self.assertTrue(group.remove(b))
        self.assertFalse(group.remove(b))
        a.set_cursor(3)
        self.assertIsNone(b._links.cursor)
        delete(group)
        self.assertFalse(a._links.follow)
        a.set_cursor(0)
        self.assertEqual(d._links.cursor,3)

    def test_duplicate_categories(self):
        ax = dict(type="category",data=list("ABABCD"))
        a,b = self.make(axis=ax),self.make(458,axis=ax)
        c = self.make(axis=dict(type="category",data=list("BAABCD")))
        group = ChartLink(a,b,c,interval=0)
        a.set_view_range(1,4)
        a.set_cursor(2)
        events = []
        b.selection_changed.connect(events.append)
        a.set_brush_range((2,3))
        self.assertEqual(events[0]["domain"],((2,4),None))
        self.assertEqual(b._links.cursor,2)
        self.assertEqual(b._links.bounds,(1,4))
        self.assertIsNone(c._links.cursor)
        self.assertIsNone(c._links.bounds)
        group.clear()
        self.assertFalse(b._links.follow)
        with self.assertRaises(ValueError):
            ChartLink(a,brush="y")
        with self.assertRaises(TypeError):
            ChartLink(object())


if __name__ == "__main__":
    unittest.main(verbosity=2)
