# -*- coding: utf-8 -*-
"""镜像方向和封口下的单元编号与两套标量插值。"""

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

    def test_attributes(self):
        k,j,i = np.indices((10,13,16))
        v = ((i-7.1)**2+(j-5.3)**2+(k-4.5)**2)
        data = dict(values=v,attribute=i+3*j-2*k,origin=[2.,3.,-1.],
                    direction=[[0.,-1.,0.],[-1.,0.,0.],[0.,0.,1.]])
        for flat in (False, True):
            for clip in ({},dict(clipBox=[[6.,1.5,.5],[14.,10.,8.]],cap=True)):
                opt = t.single("isosurface3D",data,inside="below",levels=[7.3,12.6],flatShading=flat,**clip)
                w = self.view(opt)
                obj = w._objects[0]
                batch = obj.batches[0]
                attr = batch.meta["attributes"]
                xyz = obj.meta["ijk"][attr["vertices"]]
                expect = np.clip(np.floor(xyz.mean(axis=1)).astype(int),0,np.array(v.shape[::-1])-2)
                np.testing.assert_equal(attr["cell"],expect)
                self.assertIs(obj.meta["ijk"],batch.meta["vertexFields"]["ijk"])
                hit = w.item_at(w.projection().plot.center())
                self.assertIsNotNone(hit)
                pos = obj.meta["volume"].index(hit["world"])
                np.testing.assert_allclose(hit["ijk"],pos,atol=1.e-10)
                self.assertAlmostEqual(hit["value"],pos[0]+3*pos[1]-2*pos[2])
                if not hit["cap"]:
                    self.assertAlmostEqual(hit["scalar"],hit["threshold"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
