# -*- coding: utf-8 -*-
"""跨块共享边、剖切封闭性和第二属性。"""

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
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def sphere():
    k,j,i=np.indices((19,21,25))
    x,y,z = (i-12)*.8,(j-10)*.9,(k-9)*1.25
    return dict(values=x*x+y*y+z*z, spacing=[.8,.9,1.25],origin=[-9.6,-9.,-11.25],
                attribute=z,attributeUnit="m")

def counts(o):
    a=o.meta["ijk"][o.meta["indices"]]
    _,idx=np.unique(a.reshape(-1,3),axis=0,return_inverse=True)
    t=idx.reshape(-1,3)
    edges=np.sort(np.stack([t.ravel(),np.roll(t,-1,axis=1).ravel()],axis=1),axis=1)
    return np.unique(np.unique(edges,axis=0,return_counts=True)[1],return_counts=True)

class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_manifold(self):
        for cut in ({},dict(clipBox=[[12,0,0],[24,20,18]]),
                    dict(clipBox=[[11.5,1.5,0],[24,20,18]]),
                    dict(clipPlane={"normal":[1.,.5,.15],"point":[.123,0,0]})):
            w=self.view(t.single("isosurface3D",sphere(),levels=[35.4],inside="below",cap=True,
                                 blockSize=7,**cut))
            o,=w._objects
            np.testing.assert_array_equal(counts(o)[0],[2])
            self.assertEqual(bool(cut),bool(o.meta["cap"].any()))
            np.testing.assert_allclose(o.meta["vertices"][:,2],o.meta["attribute"],atol=1.e-10)
            if not cut:
                r=np.linalg.norm(o.meta["vertices"],axis=1)
                self.assertLess(abs(r-np.sqrt(35.4)).max(),.072)
                self.assertTrue((np.sum(o.meta["normals"]*o.meta["vertices"],axis=1)>0).all())
            self.assertEqual(o.scale.unit,"m")

    def test_patches(self):
        o=t.single("isosurface3D",sphere(),levels=[24.,35.4],inside="below",blockSize=7)
        w=self.view(o)
        self.assertEqual(w._objects[0].meta["rebuilt"],36)
        self.assertEqual(set(w._objects[0].meta["triangleLevels"]),{24.,35.4})
        w.update_series(0,{"shading":False})
        self.assertEqual(w._objects[0].meta["rebuilt"],0)
        w.patch_series_data(0,{"blocks":[{"start":[7,7,7],"values":[[[130.]]]}]},base_revision=0,revision=1)
        obj,=w._objects
        self.assertEqual(obj.meta["rebuilt"],8)
        fresh=self.view(w.option())
        np.testing.assert_array_equal(obj.meta["indices"],fresh._objects[0].meta["indices"])
        np.testing.assert_array_equal(obj.meta["vertices"],fresh._objects[0].meta["vertices"])
        with self.assertRaises(ValueError):
            w.update_series(0,{"levels":[2,2]})
        with self.assertRaises(ValueError):
            w.update_series(0,{"maxTriangles":50})
        self.assertEqual(w.data_status()["revisions"],{0:1})
        self.assertIsNotNone(w.item_at(w.project([0,0,0])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
