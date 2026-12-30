# -*- coding: utf-8 -*-
"""固定 F 组输入及图墙变体，验证跨窗的任务、累计额和样本总量。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.chart_flat_scene import chart_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Checks(unittest.TestCase):
    def open(self,key):
        s = chart_scene(key,"both")
        w = s.window
        self.addCleanup(w.close)
        w.resize(1360,820)
        w._layout_all()
        s.write(4,4)
        s.move(4)
        w._layout_all()
        return s,w._series[0]

    def test_ranges(self):
        s,r = self.open("F01")
        d = r.opt["data"]
        self.assertEqual(d.shape,(2000,3))
        self.assertEqual(len(set(d[:,0])),100)
        self.assertTrue(any(item["dataIndex"]==0 for _,item in r._hits))
        self.assertTrue((d[:,2]>=d[:,1]).all())

    def test_cumulative(self):
        s,r = self.open("F02")
        self.assertEqual(len(r._values),200)
        data = s.source.matrix(4)
        after = 0.
        for v,row in zip(r._values,data,strict=True):
            after += row.get("value",0.)
            self.assertAlmostEqual(after,v["after"])

    def test_frequency(self):
        s,r = self.open("F03")
        for i in range(40):
            d = s.source.matrix(i)
            self.assertEqual(d.shape,(128,3))
            self.assertTrue((d[:-1,1]==d[1:,0]).all())
            self.assertEqual(d[:,2].sum(),10002)
            self.assertEqual(d[-1,-1],1)
            self.assertTrue((d[:,2]==0).any())


if __name__ == "__main__":
    unittest.main(verbosity=2)
