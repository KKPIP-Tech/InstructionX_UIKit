# -*- coding: utf-8 -*-
"""单侧密度与水平分布逐点对照。"""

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
from PySide6.QtCore import QPointF
from InstructionX_UIKit.charts.primitives import path_of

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

    def test_support(self):
        x = np.linspace(-4.,4.,128)
        d = np.exp(-x*x)
        group = dict(name="密度",median=0,quantiles=[-1.,1.],density=np.column_stack((x,d)))
        for hor,side in ((True,"both"),(False,"both"),(False,"left"),(False,"right")):
            s = dict(type="ridgeline" if hor else "violin",data=[group],side=side,maxWidth=60,overlap=.55)
            val,cat = dict(min=-4,max=4),dict(type="category",data=["甲"])
            w = self.view(dict(animation=False,xAxis=val if hor else cat,yAxis=cat if hor else val,series=[s]))
            r = w._series[0]
            c = r._coord
            p = c.plot
            path = r._shapes[0][0]
            expected = []
            mid = p.top()+p.height()*.9 if hor else p.center().x()
            for sign,values in ((1,range(128)),(-1,reversed(range(128)))):
                for k in values:
                    q = d[k]/d.max()
                    if hor:
                        expected.append(QPointF(c.x_axis.map(x[k],p.left(),p.right()),
                                                mid-(q*p.height()*.55 if sign>0 else 0.)))
                    else:
                        half = 0 if side==("left" if sign>0 else "right") else sign*q*30.
                        expected.append(QPointF(mid+half,c.y_axis.map(x[k],p.bottom(),p.top())))
            reference = path_of(expected,True)
            self.assertEqual(path.elementCount(),reference.elementCount())
            for i in range(path.elementCount()):
                a,b = path.elementAt(i),reference.elementAt(i)
                self.assertAlmostEqual(a.x,b.x)
                self.assertAlmostEqual(a.y,b.y)
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
