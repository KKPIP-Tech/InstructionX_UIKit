# -*- coding: utf-8 -*-
"""旋转、镜像和跨格点的标量体读数。"""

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
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def calibrated(n=10):
    k,j,i=np.indices((n,n,n))
    data={"spacing":[.5,1.5,2.],"origin":[4.,5.,-2.],
          "direction":[[0,-1,0],[1,0,0],[0,0,1]],"unit":"K",
          "axisUnits":["mm"]*3}
    data["values"]=(4.-j*1.5)+2*(5.+.5*i)+3*(-2.+k*2.)
    data["mask"]=np.zeros_like(i,dtype=bool)
    return data

class VolumeTests(unittest.TestCase):
    def test_analytic(self):
        for sign in (1,-1):
            data = calibrated(36)
            data["direction"][2][2] = sign
            v = Volume(data)
            self.assertEqual(v.handedness,sign)
            xyz=np.array([[0.,0.,0.],[3.5,31.5,32.1],[35.,35.,35.]])
            pt=v.world(xyz)
            np.testing.assert_allclose(v.index(pt),xyz)
            if sign==1:
                np.testing.assert_allclose(v.sample(xyz),pt @ np.array([1,2,3]))
                h=v.probe(pt[1])
                self.assertEqual(h["valueUnit"],"K")
                self.assertTrue(h["interpolated"])
                self.assertEqual(h["voxel"],[4,32,32])
            self.assertIsNone(v.probe(v.world([-1,1,1])))

    def test_mask_and_bounds(self):
        data=calibrated()
        data["mask"][3,3,3]=True
        v=Volume(data)
        self.assertIsNone(v.probe(v.world([2.9,2.9,2.9])))
        self.assertIsNotNone(v.probe(v.world([2.,3.,3.])))
        self.assertIsNotNone(v.probe(v.world([2.9,2.9,2.4]),"nearest"))
        with self.assertRaises(ValueError):
            v.clip([[-1,2,3],[1,2,3]])
        for args in ({"spacing":[1,0,1]},{"mask":np.zeros((3,3))},{"order":"ijk"},
                     {"direction":np.ones((3,3))},{"axisUnits":["s"]}):
            with self.assertRaises(ValueError):
                Volume(dict(data,**args))


if __name__ == "__main__":
    unittest.main(verbosity=2)
