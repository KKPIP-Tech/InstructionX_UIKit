# -*- coding: utf-8 -*-
"""结构化网格的法向、掩码和拓扑退化反例。"""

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

    def test_dense(self):
        from InstructionX_UIKit.charts.three.surfaces import normals
        nx,ny = 42,38
        x,y = np.meshgrid(np.linspace(-1.,1.,nx),np.linspace(-1.,1.,ny))
        points = np.column_stack((x.ravel(),y.ravel(),np.sin(x.ravel()+y.ravel())))
        ids = np.arange(nx*ny,dtype=np.int32).reshape(ny,nx)[:-1,:-1].ravel()
        f = (ids[:,None]+[0,1,nx+1,0,nx+1,nx]).reshape(-1,3)
        values = dict(V=points,F=f)
        w = self.view(t.single("mesh3D",values))
        state = lambda: w._objects[0].meta
        initial = state()["_heightGrid"]
        for phase in (0, .7, 1.):
            points[:,2] = np.sin(x.ravel()*3+phase)*np.cos(y.ravel()*7+phase)
            w.set_series_data(0,values)
            self.assertIs(initial,state()["_heightGrid"])
            np.testing.assert_allclose(state()["normals"],normals(points,f)[0],atol=1.e-13)
        points[100,1] += .009
        w.set_series_data(0,values)
        self.assertIsNot(initial,state()["_heightGrid"])
        np.testing.assert_allclose(state()["normals"],normals(points,f)[0],atol=1.e-13)
        good = np.ones(len(points),bool)
        good[2:42] = False
        w.set_series_data(0,dict(values,valid=good))
        np.testing.assert_allclose(state()["normals"],normals(points,f[good[f].all(axis=1)])[0],atol=1.e-13)
        w.set_series_data(0,dict(values,F=f[::-1]))
        self.assertIsNone(state().get("_heightGrid"))
        np.testing.assert_allclose(state()["normals"],normals(points,f[::-1])[0],atol=1.e-13)
        points[1] = points[0]
        before = state()
        with self.assertRaisesRegex(ValueError,"退化面"):
            w.set_series_data(0,values)
        self.assertIs(before,state())


if __name__ == "__main__":
    unittest.main(verbosity=2)
