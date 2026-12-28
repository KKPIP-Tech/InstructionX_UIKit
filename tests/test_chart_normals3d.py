# -*- coding: utf-8 -*-
"""核对网格法向和掩膜的面积权重。"""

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

    def test_weights(self):
        from InstructionX_UIKit.charts.three.surfaces import normals, unit
        from InstructionX_UIKit.charts.triangles import area_vectors
        rng = np.random.default_rng(322)
        p = rng.normal(size=(701,3)) + 1e6
        f = np.arange(700*3,dtype=np.int32).reshape(-1,3) % 700
        for faces in (f, f[1::2,::-1], f.astype(np.uint64)):
            a,b,c = p[faces].transpose(1,0,2)
            expected = np.cross(b-a,c-a)
            raw = area_vectors(p,faces,check=True)
            np.testing.assert_equal(raw,expected)
            ref = np.zeros_like(p)
            for v in faces.T:
                np.add.at(ref,v,expected)
            v,s = normals(p,faces,vectors=raw)
            np.testing.assert_allclose(v,unit(ref),atol=1e-13)
            np.testing.assert_allclose(s,unit(expected),atol=1e-13)
            self.assertIsNone(normals(p,faces, flat=False)[1])

    def test_mask(self):
        p = [[0,0,0],[1,0,1],[1,1,1],[0,2,-3]]
        opt = t.single("mesh3D", dict(V=p, F=[[0,1,2],[2,3,0]], mask=[0,0,0,1]),
                       flatShading=True)
        w = self.view(opt)
        o = w._objects[0]
        np.testing.assert_allclose(o.meta["normals"][0],np.array([-1,0,1])/np.sqrt(2))
        np.testing.assert_equal(o.meta["normals"][3],np.zeros(3))
        self.assertEqual(o.batches[0].colors.shape,(1,3,4))


if __name__ == "__main__":
    unittest.main(verbosity=2)
