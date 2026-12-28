# -*- coding: utf-8 -*-
"""大坐标、两种投影和多类型筛选与全展开命中逐项比较。"""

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
from InstructionX_UIKit.charts.three.picking import pick_batch, _pick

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

    def compare(self, batch, q, points):
        for pos in points:
            fast = pick_batch(batch,q,pos,1.5)
            ref = _pick(batch,q,pos,1.5,None)
            if ref is None:
                self.assertIsNone(fast)
                continue
            self.assertIsNotNone(fast)
            self.assertEqual(set(fast),set(ref))
            for k,v in ref.items():
                if v is None or isinstance(v,(str,bool,int)):
                    self.assertEqual(fast[k],v)
                else:
                    np.testing.assert_allclose(fast[k],v,atol=2.e-8,rtol=1.e-8)

    def test_mesh(self):
        x = np.linspace(-1,1,43)
        z = np.sin(x[:,None]*5)*np.cos(x*3)
        w = self.view(t.single("surface3D", dict(x=x,y=x,Z=z)))
        b,grid = w._objects[0].batches
        grid.meta["pickable"] = True
        for view in ("orthographic","perspective"):
            w.camera.set_camera(dict(projection=view,tilt=-.9,yaw=1.3))
            q = w.projection()
            probes = [w.project(p) for p in b.points[::193]]+[q.plot.center(),QPointF(4.,12.)]
            if view == "orthographic":
                self.assertIsNotNone(pick_batch(b,q,q.plot.center()))
                self.assertNotIn("vertices",vars(b))
                self.assertNotIn("colors",vars(b))
                self.assertNotIn("values",vars(b))
            for batch in (grid,b):
                self.compare(batch,q,probes)

    def test_marks(self):
        rng = np.random.default_rng(5)
        n = 1200
        shift = np.array([1e7,0,-5])
        p = rng.normal(size=(n,3))+shift
        u = rng.normal(size=(n,3))
        for mode in ("orthographic","perspective"):
            w = self.view(t.single("vectorField3D",dict(P=p,U=u),length=.85,reference=2.))
            w.camera.set_camera(dict(projection=mode,yaw=.39,tilt=-.17))
            q = w.projection()
            targets = [w.project(k) for k in p[::269]]+[QPointF(0.,0.),q.plot.center()]
            line,head = w._objects[0].batches
            picks = [w.project(k) for k in head.tips[::399]]
            self.assertIsNotNone(pick_batch(head,q,picks[0]))
            self.assertNotIn("vertices",vars(head))
            self.compare(head,q,targets+picks)
            line.width = rng.uniform(1.,7.,n)
            line.meta["pattern"]="dotted"
            self.compare(line,q,targets)
            for sym in ("square","circle","diamond"):
                v = self.view(t.single("scatter3D",dict(vertices=p,sizes=rng.uniform(1,9,n)),symbol=sym))
                v.camera.set_camera(dict(projection=mode,yaw=.39,tilt=-.17))
                self.compare(v._objects[0].batches[0],v.projection(),targets)


if __name__ == "__main__":
    unittest.main(verbosity=2)
