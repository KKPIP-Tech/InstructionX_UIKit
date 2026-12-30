# -*- coding: utf-8 -*-
"""方向切换、遮挡和框选事件与旋转互斥。"""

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
from PySide6.QtCore import QRectF,QPoint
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

    def chart(self):
        data = dict(ids=["后","前","旁","缺","空"],sizes=[14,16,17,14,0],
                    vertices=[[0,0,-.6],[0,0,.8],[1,0,0],[0,np.nan,0],[-1,0,0]])
        return self.view(dict(t.single("scatter3D",data,"站点"),brush3D=dict(enabled=True),
                              grid3D=dict(bounds=[[-1.5]*3,[1.5]*3])))

    def test_two_sides(self):
        w = self.chart()
        for lens in ("orthographic","perspective"):
            w.camera.set_camera({"projection":lens})
            for side,front,ix in (("+Z","前",1),("-Z","后",0)):
                w.camera.align(side,flip=False)
                area = w.rect()
                hits = w.points_in_rect(area,series="站点")
                self.assertEqual([v["id"] for v in hits],[front,"旁"])
                self.assertEqual(hits[0]["dataIndex"],ix)
                self.assertEqual(hits[0]["cameraRevision"],w.camera.revision)
                hits[0]["world"][2] = 45.
                self.assertNotEqual(w.points_in_rect(area)[0]["world"][2],45.)
                self.assertEqual(len(w.points_in_rect(area,through=True)),3)
                self.assertEqual(w.points_in_rect(QRectF(0,0,10,10)),[])
        with self.assertRaisesRegex(TypeError,"through"):
            w.points_in_rect(area,through=1)

    def test_occlusion_and_groups(self):
        w = self.chart()
        w.camera.align("+Z", flip=False)
        a = w.option()["series"]
        mesh = dict(V=[[-.5,-.5,1],[.5,-.5,1],[0,.5,1]],F=[[0,1,2]],values=[0,1,2])
        a.append(dict(type="mesh3D",data=mesh,showEdges=False))
        a.append(dict(type="scatter3D",name="遮挡",data=[[1,0,1]]))
        w.update_option({"series":a})
        self.assertFalse(w.points_in_rect(w.rect(),series=0))
        self.assertEqual(len(w.points_in_rect(w.rect(),through=True)),4)
        w.update_series(2,{"visible":False})
        self.assertEqual([h["id"] for h in w.points_in_rect(w.rect())],["旁"])
        w.update_series(1,{"visible":False})
        self.assertEqual(len(w.points_in_rect(w.rect())),2)

    def test_brush(self):
        w = self.chart()
        w.show()
        APP.processEvents()
        events = []
        w.selection_changed.connect(events.append)
        w.camera.align("+Z",flip=False)
        before = w.camera.snapshot()
        a,b = QPoint(710,454),QPoint(92,61)
        QTest.mousePress(w,Qt.LeftButton,Qt.AltModifier,a)
        QTest.mouseMove(w,b)
        QTest.mouseRelease(w,Qt.LeftButton,Qt.AltModifier,b)
        self.assertEqual(events[-1]["kind"],"brush3D")
        self.assertEqual(len(events[-1]["items"]),2)
        self.assertEqual(w.camera.snapshot(),before)
        self.assertEqual(len(w._brush_points),2)
        QTest.keyClick(w,Qt.Key_Escape)
        self.assertEqual(events[-1]["items"],[])
        self.assertFalse(w._brush_points)
        QTest.mousePress(w,Qt.LeftButton,Qt.AltModifier,a)
        QTest.mouseMove(w,b)
        QTest.keyClick(w,Qt.Key_Escape)
        QTest.mouseRelease(w,Qt.LeftButton,Qt.AltModifier,b)
        self.assertEqual(len(events),2)
        self.assertIsNone(w._marquee)
        w.update_option(dict(brush3D=dict(enabled=False)))
        QTest.mousePress(w,Qt.LeftButton,Qt.AltModifier,a)
        QTest.mouseRelease(w,Qt.LeftButton,Qt.AltModifier,b)
        self.assertNotEqual(w.camera.snapshot(),before)
        with self.assertRaisesRegex(ValueError,"brush3D"):
            w.update_option(dict(brush3D=dict(through=2)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
