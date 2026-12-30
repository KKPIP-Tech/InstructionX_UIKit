# -*- coding: utf-8 -*-
"""六边形批量聚合与过滤、重复位置及有序源索引。"""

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
from InstructionX_UIKit.charts.hex_cells import buckets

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

    def test_stable(self):
        rng = np.random.default_rng(724)
        for w,h,size in [(3500,1695,15),(8102,5808,1),(782,143,110)]:
            x,y = rng.uniform([0,0],[w,h],(65910,2)).T
            x[:3],y[:3] = [0,w,w],[0,h,h]
            v = rng.normal(size=len(x))**2
            q = (np.sqrt(3)/3*x-y/3)/size
            r = (2/3*y)/size
            s = -q-r
            a,b,c = np.rint([q,r,s])
            dx,dy,dz = abs(a-q),abs(b-r),abs(c-s)
            left = (dx>dy)&(dx>dz)
            right = ~left&(dy>dz)
            a[left] = -b[left]-c[left]
            b[right] = -a[right]-c[right]
            qa,ra,codes,keys,counts,totals = buckets(x,y,size,w,h,v)
            self.assertEqual(len(np.unique(keys)),len(keys))
            self.assertEqual(int(counts.sum()),len(x))
            index = np.searchsorted(keys,codes)
            np.testing.assert_array_equal(qa[index],a)
            np.testing.assert_array_equal(ra[index],b)
            for i in (0,len(keys)//2,len(keys)-1):
                rows = (a==qa[i])&(b==ra[i])
                self.assertEqual(counts[i],rows.sum())
                self.assertAlmostEqual(totals[i],v[rows].sum())

    def test_source(self):
        data = np.array([[0,0,4],[.1,.5,2],[np.nan,0,-1],[.1,.5,6],[1.,1.,5],[2.,2.,8]])
        w = self.view(dict(animation=False,xAxis=dict(min=0,max=1),yAxis=dict(min=0,max=1),
                           series=[dict(type="hexbin",data=data)]))
        r, = w.series_renderers
        self.assertEqual(r.count,4)
        self.assertEqual(r.total,17)
        cells = r._hits
        hit = r.hit_test(r._coord.map_point(.1,.5))
        np.testing.assert_array_equal(hit["sourceIndices"],[1,3])
        self.assertIsNone(cells.order)
        self.assertEqual(sum(b["count"] for _,b in cells),4)
        self.assertEqual(cells[1][1]["weight"],8.)
        np.testing.assert_array_equal(r.hit_test(hit["pos"])["sourceIndices"],[1,3])
        self.assertEqual([h["dataIndex"] for h in r.selected_in(r._coord.plot)],[0,1,3,4])


if __name__ == "__main__":
    unittest.main(verbosity=2)
