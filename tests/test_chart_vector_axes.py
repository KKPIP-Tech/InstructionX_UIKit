# -*- coding: utf-8 -*-
"""反向、镜像、缺测、等幅和局部视口的矢量分桶。"""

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

    def test_grid(self):
        from InstructionX_UIKit.charts.vector_layout import Vectors,components
        x = np.linspace(-1.,1.,151)
        y = np.linspace(-.9,.9,113)
        rng = np.random.default_rng(1)
        flow = rng.integers(-2,3,size=(len(y),len(x),2)).astype(np.float32)
        flow[3:8,39:82,0] = np.nan
        flow[10:112,70:,1] = np.nan
        for a,b in ((1,1),(-1,-1),(1,-1),(-1,1)):
            values = dict(x=x[::a],y=y[::b],values=flow,basis="grid",
                          direction=[[b,0],[0,a]],origin=[.08,.12])
            opt = dict(type="vectorField",density=25.,data=values)
            w = self.view(dict(animation=False,series=[opt],xAxis=dict(type="value",min=-.75,max=.5),
                               yAxis=dict(type="value",min=-.48,max=.75)))
            r = w._series[0]
            v = Vectors(r, values, 25.)
            f = v.field
            u,d = components(f,"grid")
            xx,yy = f.world(f.x,f.y[:,None])
            c,p = r._coord,r._coord.plot
            px = p.left()+(xx-c.x_axis.vmin)*v.sx
            py = p.bottom()+(yy-c.y_axis.vmin)*v.sy
            j,i = np.nonzero(f.valid & (px>=p.left()) & (px<=p.right()) & (py>=p.top()) & (py<=p.bottom()))
            cells = np.floor((px[j,i]-p.left())/25.)+(int(p.width()/25.)+1)*np.floor((py[j,i]-p.top())/25.)
            sx,sy = f.source(i,j)
            ids = sy*len(x)+sx
            order = np.lexsort((ids,-np.hypot(u[j,i],d[j,i]),cells))
            win = order[np.r_[True,np.diff(cells[order])!=0]]
            np.testing.assert_equal(v.ids,ids[win])
            np.testing.assert_equal(v.velocity,np.column_stack((u[j,i]*v.sx,d[j,i]*v.sy))[win])
            np.testing.assert_equal(v.center,np.column_stack((px[j,i],py[j,i]))[win])


if __name__ == "__main__":
    unittest.main(verbosity=2)
