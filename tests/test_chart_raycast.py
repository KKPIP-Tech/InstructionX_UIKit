# -*- coding: utf-8 -*-
"""体探针在不同步长、掩码、输入量纲和裁剪距离下的独立参考值。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three.geometry import build_object
from InstructionX_UIKit.charts.three import templates as t
from InstructionX_UIKit.charts.three.volume_data import Volume
from InstructionX_UIKit.charts.three.raycast import Rays
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Integral(unittest.TestCase):
    def test_uniform(self):
        v=Volume(dict(values=np.full((12,9,6),3.),spacing=[1,1,2]))
        for step in (.25,.5,2.1,7.):
            ray=Rays(v,dict(step=step,transfer=[[0,0],[3,.05]],termination=1),["blue"])
            h=ray.ray([2,4,30],[0,0,-1])
            self.assertAlmostEqual(h["opacity"],1-np.exp(-22*.05))
            self.assertEqual(h["rule"],"maxContribution")
            self.assertIsNone(ray.ray([2,4,30],[0,0,-1],limit=7.9))
            self.assertAlmostEqual(ray.ray([2,4,30],[0,0,-1],limit=10.)["opacity"],1-np.exp(-.1))

    def test_maximum(self):
        a=np.zeros((48,64,64),np.uint16)
        a[7,2,1]=25
        a[13,2,1]=12
        v=Volume({"values":a})
        r=Rays(v,dict(mode="mip",interpolation="nearest",step=.5),["green"])
        hit=r.ray([1,2,50],[0,0,-1])
        self.assertEqual(hit["value"],25)
        self.assertEqual(hit["voxel"],[1,2,7])
        self.assertEqual(r.ray([1,2,50],[0,0,-1],limit=39.)["value"],12)
        self.assertIsNone(r.ray([1,80,50],[0,0,-1]))
        p=Rays(v,dict(transfer=[[0,0],[5,2],[25,0]]),["green"])
        self.assertEqual(p.parameters()["emptyBricks"],7)
        with self.assertRaises(ValueError):
            Rays(v,dict(textureBudget=1024),["red"])
        with self.assertRaises(ValueError):
            Rays(v,dict(step=1.e-6),["red"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
