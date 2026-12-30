# -*- coding: utf-8 -*-
"""实显记录区分箭头、轨迹和标量格。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from types import SimpleNamespace
from PySide6.QtCore import QSize
from tests.perf.chart_probes import field_source, spatial_count

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def test_triangle_count(self):
        from InstructionX_UIKit.charts.three.heads import Heads
        p = np.ones((4,3))
        b = Heads(p,p,p,p,np.ones((4,4)),np.arange(4),np.arange(4),None,None)
        self.assertEqual(spatial_count(b),24)
        self.assertNotIn("vertices",vars(b))
        self.assertNotIn("ids",vars(b))
        self.assertEqual(spatial_count(SimpleNamespace(ids=range(74))),74)

    def test_tile_counts(self):
        for cls,key in (("TilePlane","tiles"),("BandPlane","strips")):
            p = type(cls,(),{})()
            p.key,p.size = 1,QSize(18,20)
            p.arrows = SimpleNamespace(buffer=np.zeros((30,8)))
            r = field_source(p,{})
            self.assertEqual(r[key],30)
            self.assertNotIn("segments",r)

    def test_sources(self):
        p = SimpleNamespace(key=1,size=QSize(660,320),arrows=SimpleNamespace(buffer=np.zeros((18,7))))
        layers = {1:SimpleNamespace(capacity=64)}
        r = field_source(p,layers)
        self.assertEqual((r["segments"],r["capacity"]),(18,64))
        self.assertNotIn("arrows",r)
        p.arrows = [0,1,2]
        self.assertEqual(field_source(p,layers)["arrows"],3)
        p.field = SimpleNamespace(values=np.zeros((36,74)))
        self.assertEqual(field_source(p,layers)["shape"],(36,74))


if __name__ == "__main__":
    unittest.main(verbosity=2)
