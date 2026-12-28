# -*- coding: utf-8 -*-
"""平行坐标筛选在重排、刷新、取消手势及独立导出期间保持源列语义。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt,QPointF
from PySide6.QtTest import QTest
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

    def make(self):
        self.rows = [[4.,8.,2.],[7.,6.,3.],[2.,6.,1.],[6.,1.,7.]]
        w = self.view(dict(animation=False,chartStyle=dict(preset="analysis"),
                           parallelAxis=[dict(name=t,min=0,max=10) for t in ("甲","乙","丙")],
                           series=[dict(type="parallel",name="对比",chartMode="axes",data=self.rows)]))
        w.show()
        APP.processEvents()
        self.events = []
        w.selection_changed.connect(self.events.append)
        self.w,self.r = w,w.series_renderers[0]
        self.assertTrue(self.r.geometry(1.).canvas().commands)

    def gesture(self,a,b,esc=False):
        w=self.w
        QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,a.toPoint())
        QTest.mouseMove(w,b.toPoint())
        if esc:
            QTest.keyClick(w,Qt.Key_Escape)
        QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,b.toPoint())
        APP.processEvents()
        w._layout_all()

    def test_drag_cancel(self):
        self.make()
        w,r = self.w,self.r
        a,b,c = [a["head"].center() for a in r._axes]
        self.gesture(a,c)
        self.assertEqual(w.parallel_axes()["order"],(1,2,0))
        def point(index,y):
            return QPointF(r._axes[index]["x"],r._area.bottom()-y*.1*r._area.height())
        self.gesture(point(0,5.),point(0,7.))
        state = w.parallel_axes()
        self.assertEqual(state["sourceIndices"],[1,2])
        self.assertEqual(list(state["filters"]),[1])
        self.gesture(point(2,8.),point(2,4.),True)
        self.assertEqual(w.parallel_axes(),state)
        self.assertEqual(len(self.events),2)
        self.gesture(point(2,8.),point(2,4.))
        self.assertEqual(w.parallel_axes()["sourceIndices"],[1])
        self.assertEqual(self.events[-1]["seriesIndex"],0)
        self.gesture(point(0,7.),point(0,7.))
        self.assertNotIn(1,w.parallel_axes()["filters"])

    def test_api(self):
        self.make()
        w = self.w
        before = w.export_image()
        self.assertTrue(w.set_parallel_axes(order=[2,1,0],filters={1:(5,7),0:(0,6)}))
        self.assertEqual(w.parallel_axes()["sourceIndices"],[2])
        self.assertNotEqual(w.export_image(),before)
        self.assertTrue(w.submit_frame({"对比":self.rows[::-1]},sequence=1,timestamp_ns=1))
        self.assertEqual(w.parallel_axes()["sourceIndices"],[1])
        self.assertEqual(w.parallel_axes()["order"],(2,1,0))
        self.assertEqual(w.option()["series"][0]["data"],self.rows[::-1])
        for invalid in (dict(order=[0,0,1]),dict(filters={2:(9.,0.)}),dict(filters={-1:(0,1)})):
            with self.assertRaises(ValueError):
                w.set_parallel_axes(**invalid)
        self.assertEqual(w.parallel_axes()["sourceIndices"],[1])
        self.assertTrue(w.set_parallel_axes(filters={}))
        self.assertEqual(w.parallel_axes()["sourceIndices"],list(range(4)))
        self.assertFalse(w.set_parallel_axes(filters={}))
        self.assertIsNone(w.parallel_axes(series="无"))
        with self.assertRaises(ValueError):
            w.set_series_data(0,[[20.,15.]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
