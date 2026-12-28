# -*- coding: utf-8 -*-
"""核对缺测和多次缩放下等值线的路径、线型及标注位置。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt
from InstructionX_UIKit.charts.primitives import Geometry,path_of
from InstructionX_UIKit.charts.series_field import _contour_path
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

    def test_projection(self):
        x = np.linspace(-1.,1.,257)
        values = x**2+x[:,None]**2
        values[64:96,172:208] = np.nan
        cfg = dict(type="contour",levels=[.13,.3,.65,1.1],data=dict(x=x[::-1],y=x,values=values[:,::-1]))
        w = self.view(dict(animation=False,series=[cfg]))
        for lo,hi in ((-1.,1.),(-.63,.85),(-.71,-.1)):
            w.set_view_range(lo,hi)
            w._layout_all()
            r = w._series[0]
            c = r._coord
            for group in r.paths.values():
                for path in group:
                    for style in [dict(width=1.25),dict(type="dashed"),dict(join="bevel",opacity=.65)]:
                        a,b = Geometry(c.plot),Geometry(c.plot)
                        stroke,at = _contour_path(c,path,a,style,r.color())
                        points = [c.map_point(x,y) for x,y in path]
                        b.polyline(points,style,r.color())
                        self.assertEqual(stroke,path_of(points))
                        self.assertEqual(a.items,b.items)
                        for j in [0,len(points)//4,-1]:
                            self.assertEqual(at(j),points[j])


if __name__ == "__main__":
    unittest.main(verbosity=2)
