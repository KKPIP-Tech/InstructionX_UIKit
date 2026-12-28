# -*- coding: utf-8 -*-
"""逐顶点比较规则曲面与通用三角网法向。"""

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

    def test_exact_weights(self):
        from InstructionX_UIKit.charts.three.surfaces import normals
        rng = np.random.default_rng(328)
        for shape in ((2,2),(2,7),(6,2),(11,13),(25,39)):
            y,x = [np.cumsum(rng.uniform(.01,4,n)) for n in shape]
            for direction in ([[1,0],[0,1]],[[0,1],[1,0]],[[.8,.6],[-.6,.8]]):
                d = dict(x=x[::-1],y=y,origin=[1.2,-3.8],direction=direction,Z=rng.normal(size=shape))
                w = self.view(t.single("surface3D",d,"曲面",exaggeration=2.3,baseline=-5))
                layout = w._objects[0].meta["_gridLayout"]
                original = layout.smooth
                self.assertIsNotNone(original)
                for k in range(3):
                    z = rng.normal(size=shape)
                    self.assertTrue(w.set_series_data(0,dict(d,Z=z)))
                    o = w._objects[0]
                    self.assertIs(o.meta["_gridLayout"].smooth,original)
                    b = o.batches[0]
                    expect = normals(b.points,b.indices)[0]
                    np.testing.assert_allclose(o.meta["normals"],expect,atol=2e-13)

    def test_hole_and_flat_faces(self):
        z = np.arange(56,dtype=float).reshape(7,8)
        p = dict(Z=z)
        w = self.view(t.single("surface3D",p))
        z[2,4] = np.nan
        self.assertTrue(w.set_series_data(0,p))
        self.assertIsNone(w._objects[0].meta["_gridLayout"].smooth)
        z[2,4] = 100
        self.assertTrue(w.set_series_data(0,p))
        w.update_series(0,{"flatShading":True})
        o = w._objects[0]
        ref = self.view(t.single("surface3D",p,flatShading=True))
        np.testing.assert_equal(o.batches[0].colors,ref._objects[0].batches[0].colors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
