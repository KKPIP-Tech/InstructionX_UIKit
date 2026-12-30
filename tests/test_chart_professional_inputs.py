# -*- coding: utf-8 -*-
"""逐型核对百万点权重、原时段、对称轮廓、非对称区间和量档。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import QRectF
from tests.perf.chart_flat_scene import chart_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ProfessionalInputs(unittest.TestCase):
    def sample(self,key):
        s = chart_scene(key,"both")
        self.addCleanup(s.window.close)
        w = s.window
        w.resize(1340,780)
        w._layout_all()
        s.write(31,3100)
        w._layout_all()
        self.assertEqual(w.data_status()["lastFrame"][:2],(31,3100))
        return s,w.series_renderers[0]

    def test_cloud(self):
        s,r = self.sample("H01")
        data = s.source.values(31)
        self.assertEqual(r.count,1000000)
        self.assertEqual(r.total,float(data[:,2].sum()))
        c = r._coord
        rect = QRectF(c.map_point(12,37),c.map_point(13,36))
        expected = np.flatnonzero((data[:,0]>=12)&(data[:,0]<=13)&(data[:,1]>=36)&(data[:,1]<=37))
        self.assertGreater(len(expected),5)
        self.assertEqual([h["dataIndex"] for h in r.selected_in(rect)],expected.tolist())
        s.move(5)
        s.window._layout_all()
        ok = (data[:,0]>=c.x_axis.vmin)&(data[:,0]<=c.x_axis.vmax)
        self.assertEqual(r.count,int(ok.sum()))
        self.assertEqual(r.total,float(data[ok,2].sum()))
        self.assertEqual(sum(h["count"] for _,h in r._hits),r.count)

    def test_intervals(self):
        s,r = self.sample("H02")
        self.assertEqual(len(r._hits),10000)
        self.assertLess(len(r.merged),10000)
        states = set()
        for i in (0,1,2,3,4,5,6,7,8,9,556,6239,9999):
            row,a,b,state = r.data_view()[i]
            hit = r.hit_test(r.point(row,(a+b)/2.))
            self.assertEqual((hit["id"],hit["state"],hit["lane"]),(i,state,row))
            states.add(state)
        self.assertTrue({"离线","未知"}<=states)

    def test_distributions(self):
        s,r = self.sample("H03")
        self.assertEqual(len(r._shapes),64)
        for path,i,row,x,y in r._shapes:
            self.assertEqual(len(y),128)
            m = row["median"]
            info = r.probe(i,m)
            self.assertEqual((info["dataIndex"],info["median"]),(i,m))
            self.assertAlmostEqual(info["density"],float(np.interp(m,x,y)))
            self.assertAlmostEqual(path.boundingRect().center().x(),r._coord.map_point(i,m).x(),places=5)
            self.assertAlmostEqual(path.boundingRect().width()/max(y),r._coord.plot.width()/64*.82,places=5)

    def test_ranges(self):
        s,r = self.sample("H06")
        data = s.source.values(31)
        self.assertEqual(len(data),256)
        for i,(_,c,a,b) in enumerate(data):
            hit = r.value_at_index(i)
            self.assertEqual((hit["center"],hit["low"],hit["high"]),(c,a,b))
            self.assertGreater(b-c,c-a)
        s,r = self.sample("H07")
        levels = s.source.values(31)
        self.assertEqual(len(r._hits),256)
        self.assertEqual(r.total,levels[:,2:].sum())
        self.assertEqual(r.peak,levels[:,2:].sum(axis=1).max())
        for _,h in r._hits:
            self.assertEqual(list(levels[h["dataIndex"]]),h["rawValue"])
        s,r = self.sample("H08")
        self.assertEqual(len(r._hits),32)
        self.assertEqual(r._hits[0][1]["target"],-20.)
        self.assertEqual(r._hits[1][1]["value"],128.)
        self.assertEqual(r._hits[1][1]["ranges"],[-35.,0.,40.,70.,100.])
        for _,h in r._hits:
            self.assertTrue(r._coord.plot.contains(h["pos"]))
            self.assertEqual(h["difference"],h["value"]-h["target"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
