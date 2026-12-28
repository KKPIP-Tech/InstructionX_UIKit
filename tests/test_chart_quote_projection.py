# -*- coding: utf-8 -*-
"""逐形状核对交易窗口缩放前后量价投影、空心、影线和停牌。"""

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
from InstructionX_UIKit.charts import templates as t
from InstructionX_UIKit.charts.financial import build_rows
from InstructionX_UIKit.charts.primitives import Geometry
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

    def test_shapes(self):
        n = 4020
        x = np.arange(n)
        o = 105.+14.*np.sin(.01*x)
        c = o+1.5*np.cos(.213*x)
        p = np.column_stack((o,c,np.minimum(o,c)-1.,np.maximum(o,c)+1.)).tolist()
        v = (81+77*np.sin(x*.5)).tolist()
        for j in (0,34,193,194,199,2138):
            p[j] = v[j] = None
        for j in range(345,468):
            p[j] = [101.,101.,101.,101.]
        for i,option in enumerate(t.price_volume(list(map(str,x)),p,v,names=["p","v"])):
            opt = option["series"][0]
            for hollow,width in [(False,1.),("down",.3),("both",0.),(True,3.)]:
                opt.update(hollow=hollow,itemStyle=dict(opacity=.62,borderWidth=width),
                           lowerWickWidth=.5,upperWickWidth=width)
                option.update(animation=False,yAxis=dict(type="value",min=20 if i else 94,max=900 if i else 112))
                w = self.view(option)
                for lo,hi in [(0,n-1),(3,816),(314,402)]:
                    w.set_view_range(lo,hi)
                    w._layout_all()
                    r = w.series_renderers[0]
                    g, hits = Geometry(r._geometry.plot),[]
                    build_rows(r,g,r._quote_groups,hits,bool(i))
                    self.assertEqual(r._hits,hits)
                    self.assertEqual(r._geometry.items,g.items)
                w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
