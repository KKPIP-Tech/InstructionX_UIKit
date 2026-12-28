# -*- coding: utf-8 -*-
"""绕所选点转动，相机旋转量取按下后的总位移。"""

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


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_selected(self):
        for point in ([.58,.32,.71],[.98,-.98,.98]):
            w = self.view(dict(grid3D=dict(bounds=[[-1.]*3,[1.]*3],scale=[1.6,1.,.9]),
                               series=[dict(type="scatter3D",data=[dict(value=point,id="主")])]))
            for mode in ("orthographic","perspective"):
                w.camera.reset()
                w.camera.set_camera(dict(yaw=1.,tilt=.45,projection=mode))
                pos = w.project(point)
                w._begin(pos,Qt.NoModifier)
                w._finish(pos)
                self.assertIsNotNone(w.selected_item())
                before = w.camera.snapshot()
                w._begin(QPointF(),Qt.NoModifier)
                for x,y in ((14,19),(450,0),(100,210),(12,430),(-145,120)):
                    w._gesture.drag(w.camera,QPointF(x,y))
                    self.assertLess((w.project(point)-pos).manhattanLength(),1.e-6)
                w.cancel_gesture()
                self.assertEqual(w.camera.snapshot(),before)
                w.navigator.begin(QPointF())
                w.navigator.finish(QPointF(150,230))
                self.assertLess((w.project(point)-pos).manhattanLength(),1.e-6)
                for key in (Qt.Key_Left,Qt.Key_Up,Qt.Key_Down):
                    QTest.keyClick(w,key)
                    self.assertLess((w.project(point)-pos).manhattanLength(),1.e-6)
                w._begin(QPointF(),Qt.NoModifier)
                w._finish(QPointF(65,80))
                self.assertLess((w.project(point)-pos).manhattanLength(),1.e-6)

    def test_new_point_and_deselect(self):
        w = self.view(dict(grid3D=dict(bounds=[[-1.]*3,[1.]*3]),
                           series=[dict(type="scatter3D",data=[dict(id="a",value=[0,0,0])])]))
        pos = w.project([0,0,0])
        w._begin(pos,Qt.NoModifier)
        w._finish(pos)
        next_point = [0,.5,.4]
        w.set_series_data(0,[dict(id="a",value=next_point)])
        pos = w.project(next_point)
        w._begin(QPointF(),Qt.NoModifier)
        w._finish(QPointF(120,-90))
        self.assertLess((w.project(next_point)-pos).manhattanLength(),1.e-6)
        w.set_series_data(0,[dict(id="b",value=next_point)])
        self.assertIsNone(w.selected_item())
        before = w.camera.pose.pivot
        w._begin(QPointF(),Qt.NoModifier)
        w._finish(QPointF(120,-90))
        self.assertEqual(w.camera.pose.pivot,before)
        self.assertGreater((w.project(next_point)-pos).manhattanLength(),2.)


if __name__ == "__main__":
    unittest.main(verbosity=2)
