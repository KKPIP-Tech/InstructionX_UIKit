# -*- coding: utf-8 -*-
"""核验三维坐标系六向切换、正反投影、平面与上传。"""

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
from InstructionX_UIKit.charts.three.camera import FACES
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

    def widget(self):
        w = self.view(dict(grid3D={"bounds":[[-2,-3,-1],[2,3,1]],"scale":[1.,1.,1.6]},
                           series=[dict(type="scatter3D",data=[[0.,0.,0.]])]))
        return w

    def test_six_faces_in_both_projections(self):
        w = self.widget()
        versions = w.diagnostics()["geometryRevision"]
        batches = {key:id(b) for key,b in w._draw_batches(resident=True)}
        for lens in ("orthographic","perspective"):
            w.camera.set_camera({"projection":lens})
            for face in FACES:
                with self.subTest(face=face,lens=lens):
                    w.camera.align(face,flip=False)
                    view = w.projection()
                    side = int(face[0]=="-")
                    axis = "XYZ".index(face[1])
                    self.assertEqual(list(w._grid.active(view)),[(axis,side)])
                    plane, = [b for k,b in w._draw_batches() if k[0]==-1]
                    xyz = plane.vertices
                    self.assertTrue(np.all(xyz[:,:,axis]==w._bounds[side,axis]))
                    axes = np.nonzero((xyz[:,0]!=xyz[:,1]).any(axis=0))[0]
                    self.assertEqual(set(axes),set(range(3))-{axis})
                    p = view.project(xyz)
                    # 两组线各自贯穿整个面，正交视图与正对该面的透视视图都应闭合。
                    self.assertEqual(sum(abs(a[0]-b[0])<1.e-6 for a,b in p),7)
                    self.assertEqual(sum(abs(a[1]-b[1])<1.e-6 for a,b in p),7)
                    self.assertTrue(np.all(p[:,:,2]<0))
                    self.assertEqual(len(plane.ids),14)
                    self.assertEqual({key:id(b) for key,b in w._draw_batches(resident=True)},batches)
        self.assertEqual(versions,w.diagnostics()["geometryRevision"])

    def test_rotated_and_inverted(self):
        w = self.widget()
        for yaw in (.63,1.74,3.51,5.89):
            for tilt in (.68,-.68,1.95,-2.47):
                w.camera.set_camera(dict(yaw=yaw,tilt=tilt))
                q = w.projection()
                self.assertEqual(list(w._grid.active(q)),[(i,int(a<0)) for i,a in enumerate(q.basis[2])])
                for _,b in w._draw_batches():
                    if "plane" in b.meta:
                        moved = np.flatnonzero(np.ptp(b.vertices,axis=1).any(axis=1))
                        self.assertEqual(len(moved),14)
        w.update_option(dict(grid3D=dict(show=False)))
        self.assertTrue(all(k[0]>=0 for k,_ in w._draw_batches()))

    def test_flat_data_and_shifted_eye(self):
        w = self.view(t.single("scatter3D",[[1,1,1],[2,2,1]]))
        self.assertEqual(len(w._grid.planes),1)
        w.camera.align("-Z")
        self.assertEqual(list(w._grid.active(w.projection())),[(2,0)])
        w.camera.set_camera(dict(yaw=0.,tilt=0.,projection="perspective",pivot=(2.,0.,0.)))
        self.assertEqual(list(w._grid.active(w.projection())),[])

    @unittest.skipUnless(APP.platformName()=="windows","需 Windows 图形设备")
    def test_resident(self):
        w = self.widget()
        w.show()
        QTest.qWait(310)
        self.assertTrue(w.capabilities()["deviceActive"],w.diagnostics())
        first = w.diagnostics()
        for face in FACES:
            w.camera.align(face,flip=False)
            QTest.qWait(82)
            d=w.diagnostics()
            self.assertEqual(d["cameraRevision"],w.camera.revision)
            self.assertEqual(d["geometryBytes"],first["geometryBytes"])
            self.assertEqual(d["bufferBytes"],first["bufferBytes"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
