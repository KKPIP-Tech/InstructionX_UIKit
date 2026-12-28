# -*- coding: utf-8 -*-
"""核对不同图元的三角形预算及超限后的原图保留。"""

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
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three import templates as t

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w


    def threshold(self,kind,data,expected,**opt):
        w = self.view(t.single(kind,data,maxTriangles=expected,**opt))
        before = w._objects[0]
        with self.assertRaisesRegex(ValueError,"maxTriangles"):
            w.update_series(0,dict(maxTriangles=expected-1))
        self.assertIs(w._objects[0],before)
        self.assertEqual(w.option()["series"][0]["maxTriangles"],expected)

    def test_solid(self):
        self.threshold("bar3D",[[1,2,0,1],[2,2,0,0]],16,zeroPlane=True)
        self.threshold("voxel3D",[[1,0,0,0],[2,0,0,1]],20)
        self.threshold("vectorField3D",dict(P=[[0,0,0],[1,0,1]],U=[[0,0,0],[0,2,0]]),6)
        self.threshold("tensor3D",dict(means=[[0,0,0]],covariance=[np.eye(3)]),24,
                       detail=6,mode="covariance")

    def test_mesh(self):
        self.threshold("mesh3D",dict(V=[[0,0,1],[1,0,0],[1,1,0],[0,1,0]],
                                     F=[[0,1,2],[0,2,3]]),2)
        self.threshold("surface3D",dict(Z=np.ones((5,7))),48)
        self.threshold("mesh3D",dict(gain=np.ones((3,5)),azimuth=[0,90,180,270,360],
                             elevation=[-60,0,60]),16,mode="radiation")

    def test_multiple_tubes(self):
        d = dict(vertices=[[0,0,0],[1,0,0],[2,0,0],[3,0,0],[3,0,1]],offsets=[0,3])
        for caps,direction,count in ((True,False,60),(False,False,36),(True,True,72)):
            self.threshold("streamline3D",d,count,caps=caps,direction=direction,mode="tube",sides=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
