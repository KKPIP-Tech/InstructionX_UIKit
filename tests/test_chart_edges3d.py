# -*- coding: utf-8 -*-
"""实窗斜视共面线与三角面的深度一致性。"""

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
from PySide6.QtGui import QColor, QImage
from InstructionX_UIKit.theme import T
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

    def config(self):
        u = np.linspace(-1,1,9)
        x,y = np.meshgrid(u,u)
        style = dict(color=T("color.text.primary"),width=1.35,opacity=1.)
        return dict(t.single("surface3D",dict(x=u,y=u,values=.31*x+.17*y),shading=False,
                             color=T("color.bg.base"),lineStyle=style),
                    grid3D=dict(show=False),viewNavigator=dict(show=False))

    def test_only_coplanar(self):
        w = self.view(self.config())
        obj = w._objects[0]
        self.assertTrue(obj.batches[0].meta["overlayEdges"])
        self.assertNotIn("overlayEdges",obj.batches[1].meta)
        w.update_series(0,dict(showEdges=False))
        self.assertNotIn("overlayEdges",w._objects[0].batches[0].meta)

    @unittest.skipUnless(APP.platformName()=="windows","需实际的图形设备")
    def test_slanted_plane(self):
        w = self.view(self.config())
        w.resize(760,465)
        w.show()
        for mode in ("orthographic","perspective"):
            for yaw,tilt in ((.63,.43),(.92,-.93),(1.35,.92)):
                w.camera.set_camera(dict(yaw=yaw,tilt=tilt,projection=mode))
                QTest.qWait(110)
                self.assertTrue(w.capabilities()["deviceActive"],w.diagnostics())
                img = w._surface.grabFramebuffer().convertToFormat(QImage.Format_RGBA8888)
                a = np.frombuffer(img.constBits(),np.uint8).reshape(img.height(),img.width(),4)
                b = w._objects[0].batches[-1]
                projected = w.projection().project(b.vertices)[:,:,:2]
                edge = projected*[img.width()/w.width(),img.height()/w.height()]
                mid = (edge[:,0,:]*.43+edge[:,1,:]*.57).astype(int)
                bg = np.asarray(QColor(T("color.bg.base")).getRgb()[:3])
                ink = (np.abs(a[:,:,:3]-bg)>55).any(axis=2)
                missing = sum(not ink[y-1:y+2,x-1:x+2].any() for x,y in mid)
                self.assertEqual(missing,0,(mode,yaw,missing))


if __name__ == "__main__":
    unittest.main(verbosity=2)
