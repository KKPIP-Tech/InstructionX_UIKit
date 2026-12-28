# -*- coding: utf-8 -*-
"""对比独立线段的路径及样式，按实时修订和滚动窗口重建累计值。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import T
import numpy as np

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

    def test_same_result(self):
        ys = [dict(kind="start",value=56),
              *[dict(kind="delta",value=8.*np.cos(i*.43)) if i%23 else dict(kind="subtotal")
                for i in range(1,99)],dict(kind="total")]
        ys[11]["itemStyle"] = dict(radius=3,opacity=.4,color=T("color.primary"))
        opt = dict(animation=False,xAxis=dict(type="category",data=list(map(str,range(100)))),
                   yAxis=dict(min=-20,max=120),series=[dict(type="waterfall",data=ys)])
        first = self.view(opt)
        opt["series"][0]["connectorStyle"] = dict(type="dashed",width=1.)
        other = self.view(opt)
        for start,end in [(0,99),(26,50),(19,40)]:
            for w in (first,other):
                self.assertTrue(w.set_view_range(start,end))
                w._layout_all()
            a,b = [w.series_renderers[0] for w in (first,other)]
            self.assertEqual(a._values,b._values)
            left,right = a._geometry.items,b._geometry.items
            self.assertEqual(len(left),len(right))
            for l,r in zip(left,right):
                self.assertEqual((l.fill,l.stroke,l.width),(r.fill,r.stroke,r.width))
                self.assertEqual(l.path.elementCount(),r.path.elementCount())
                for i in range(l.path.elementCount()):
                    u,v = l.path.elementAt(i),r.path.elementAt(i)
                    self.assertAlmostEqual(u.x,v.x)
                    self.assertAlmostEqual(u.y,v.y)
                    self.assertEqual(u.type,v.type)
            if start == 0:
                self.assertLess(a._geometry.items[22].fill.alphaF(),.5)

    def test_rolling(self):
        rows = [dict(kind="start",value=40),dict(kind="delta",value=4),dict(kind="total")]
        w = self.view(dict(animation=False,xAxis=dict(type="category"),
                           series=[dict(type="waterfall",data=rows)]))
        r, = w.series_renderers
        initial = r._state
        w._layout_all(force=True)
        self.assertIs(initial,r._state)
        self.assertTrue(w.patch_series_data(0,dict(start=1,end=2,rows=[dict(kind="delta",value=7)]),
                                            base_revision=0, revision=1))
        w._layout_all()
        self.assertIsNot(initial,r._state)
        self.assertEqual(r._values[-1]["after"],47.)
        self.assertTrue(w.append_series_data(0,[dict(kind="delta",value=-7)],sequence=1,capacity=3))
        w._layout_all()
        self.assertEqual(r._values[-1]["after"],40.)
        self.assertEqual(r._values[0]["before"],40.)


if __name__ == "__main__":
    unittest.main(verbosity=2)
