# -*- coding: utf-8 -*-
"""变焦锚点在正交和透视、六轴和任意朝向、放大和缩小时保持稳定。"""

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
from PySide6.QtGui import QWheelEvent
from PySide6.QtCore import QPoint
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

    def wheel(self, w, p, steps):
        event = QWheelEvent(p,p,QPoint(),QPoint(0,steps*120),Qt.NoButton,Qt.NoModifier,
                            Qt.ScrollUpdate,False)
        APP.sendEvent(w,event)
        return event.isAccepted()

    def test_anchor(self):
        w = self.view(dict(grid3D=dict(bounds=[[-1.]*3,[1.]*3],scale=[1.6,1.,.9]),
                           series=[dict(type="scatter3D",data=[])]))
        for proj in ("perspective","orthographic"):
            for face in ("+Z","-Z","+X","-X","+Y","-Y",None):
                w.camera.set_camera(dict(projection=proj))
                w.camera.reset()
                if face:
                    w.camera.align(face,flip=False)
                for sign in (1,-1):
                    point = np.array([.58,.32,.71])*sign
                    w.set_series_data(0,[point])
                    pos = w.project(point)
                    self.assertIsNotNone(w.item_at(pos))
                    for step in [1]*6+[-1]*6:
                        self.assertTrue(self.wheel(w,pos,step))
                        self.assertLess((w.project(point)-pos).manhattanLength(),1.e-6)
                    self.assertAlmostEqual(w.camera.pose.zoom,1.)
                    np.testing.assert_allclose(w.camera.pose.pivot,[0]*3,atol=1.e-12)

    def test_empty_limits(self):
        w = self.view(dict(camera=dict(projection="perspective"),series=[]))
        pos = QPointF(220,185)
        world = w.projection().unproject(pos.x(),pos.y(),0.)
        for i in range(6):
            self.assertTrue(self.wheel(w,pos,3))
        self.assertEqual(w.camera.pose.zoom,8.)
        rev = w.camera.revision
        self.wheel(w,pos,2)
        self.assertFalse(self.wheel(w,QPointF(-1,-1),1))
        self.assertEqual(w.camera.revision,rev)
        self.assertLess((w.project(world)-pos).manhattanLength(),1.e-6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
