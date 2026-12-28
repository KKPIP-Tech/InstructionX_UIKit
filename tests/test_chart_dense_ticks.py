# -*- coding: utf-8 -*-
"""核对密集类目下网格与文字的绘制上界及原始类目位置。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFontMetricsF
from InstructionX_UIKit.charts.canvas_static import _grid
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

    def test_categories(self):
        labels = ["甲" if i%13 else f"交易日 {i}" for i in range(20000)]
        w = self.view(dict(animation=False,xAxis=dict(type="category",data=labels),
                           series=[dict(type="line",name="价格",data=list(range(len(labels))))]))
        c = w.primary_coord()
        fm = QFontMetricsF(c.x_axis.label_font())
        for a,b in ((0,19999),(2016,13317),(2203,2209)):
            w.set_view_range(a,b)
            w._layout_all()
            ticks = list(c._category_ticks(fm))
            self.assertLess(len(ticks),65)
            commands = []
            _grid(commands,c)
            self.assertLess(sum(s[0]=="stroke" for s in commands),80)
            self.assertEqual(len(c.x_axis.categories),b-a+1)
            self.assertAlmostEqual(ticks[0][0],c.map_point(a,0).x())
            if b-a < 10:
                self.assertEqual(len(ticks),b-a+1)
            else:
                self.assertTrue(all(t[1] is not None for t in ticks))
            right = float("-inf")
            for x,text in ticks:
                self.assertEqual(c.invert_x(QPointF(x,c.plot.center().y())),round((x-c.plot.left())/c.plot.width()*(b-a+1)-.5))
                if text is None:
                    continue
                half = fm.horizontalAdvance(text)/2
                self.assertGreaterEqual(x-half,right-.001)
                right = x+half
            self.assertFalse(w.export_image().isNull())

    def test_lanes(self):
        n = 1000
        w = self.view(dict(animation=False,yAxis=dict(type="category",data=["行"]*n),
                           xAxis=dict(type="value"),series=[dict(type="bar",data=list(range(n)))]))
        c = w.primary_coord()
        fm = QFontMetricsF(c.y_axis.label_font())
        ticks = list(c._y_ticks(fm))
        self.assertEqual(len(list(c._y_ticks())),n)
        self.assertLess(len(ticks),28)
        self.assertTrue(all(b[1]-a[1]>=fm.height() for a,b in zip(ticks,ticks[1:])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
