# -*- coding: utf-8 -*-
"""对照排序参考检查原编号、反向网格、旋转基、相同模长和缺测格。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
import numpy as np
from InstructionX_UIKit.charts.vector_layout import strongest
from InstructionX_UIKit.charts.series_field import vector_entries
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

    def test_extrema(self):
        rng = np.random.default_rng(473)
        n = 9870
        for size in (1,90,3200,2**24):
            cells = rng.integers(0,size,n)
            power = rng.integers(1,11,n).astype(float)
            idx = np.flatnonzero(rng.integers(0,3,n))
            for original in (np.arange(n),rng.permutation(n)):
                order = idx[np.lexsort((original[idx],-power[idx],cells[idx]))]
                expected = order[np.r_[True,np.diff(cells[order])!=0]]
                np.testing.assert_equal(strongest(cells[idx],power,idx,original),expected)
            first = idx[np.lexsort((idx,-power[idx],cells[idx]))]
            np.testing.assert_equal(strongest(cells[idx],power,idx),
                                    first[np.r_[True,np.diff(cells[first])!=0]])

    def test_vectors(self):
        x,y = np.linspace(1.,4.,161),np.linspace(-1.,1.,95)
        X,Y = np.meshgrid(x,y)
        field = np.stack((np.sign(X-2.),np.sign(Y)),axis=-1)
        field[4:16,111:149,:] = np.nan
        for a,b in [(1,1),(1,-1),(-1,1),(-1,-1)]:
            data = dict(x=x[::a],y=y[::b],values=field[::b,::a],basis="grid",direction=[[0,1],[-1,0]])
            opt = dict(type="vectorField",density=47.,data=data)
            w = self.view(dict(animation=False,series=[opt]))
            r = w._series[0]
            f,ids,raw = vector_entries(data)
            p = r._coord.plot
            sx = p.width()/(r._coord.x_axis.vmax-r._coord.x_axis.vmin)
            sy = -p.height()/(r._coord.y_axis.vmax-r._coord.y_axis.vmin)
            px = p.left()+(raw[:,0]-r._coord.x_axis.vmin)*sx
            py = p.bottom()+(raw[:,1]-r._coord.y_axis.vmin)*sy
            cells = np.floor((px-p.left())/47.)+(int(p.width()/47.)+1)*np.floor((py-p.top())/47.)
            order = np.lexsort((ids,-np.hypot(*raw[:,2:].T),cells))
            win = order[np.r_[True,np.diff(cells[order])!=0]]
            np.testing.assert_equal(r._arrows.ids,ids[win])
            for idx,center,delta in r._arrows:
                i = np.flatnonzero(ids==idx)[0]
                np.testing.assert_allclose([center.x(),center.y()],[px[i],py[i]])
                self.assertAlmostEqual(delta.x()*sy*raw[i,3],delta.y()*sx*raw[i,2])
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
