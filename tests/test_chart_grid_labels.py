# -*- coding: utf-8 -*-
"""核对可见轴名、刻度、导航器和相机过轴。"""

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
from PySide6.QtCore import QRectF
from PySide6.QtGui import QFontMetricsF
from InstructionX_UIKit.theme import T
from InstructionX_UIKit.charts.axes import chart_font
from InstructionX_UIKit.charts.three.camera import FACES
from InstructionX_UIKit.charts.three.grid import axis_layout, guide_edges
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

    def test_names(self):
        w = self.view(dict(grid3D={"bounds":[[-2,-2,-1],[2,2,1]],"labels":["水平","纵深","高度"]},
                           series=[dict(type="scatter3D",data=[[0.,0.,0.]])]))
        w._layout_children()
        fm = QFontMetricsF(chart_font(T("font.xs")))
        for lens in ("orthographic","perspective"):
            w.camera.set_camera({"projection":lens})
            for face in FACES:
                w.camera.align(face,flip=False)
                q = w.projection()
                labels,ticks = axis_layout(w,q,fm)
                names = {a for a,n,t,r in labels if n}
                self.assertEqual(names,set(range(3))-{"XYZ".index(face[1])})
                self.assertTrue(ticks)
                for j,(axis,name,txt,rect) in enumerate(labels):
                    self.assertIn(axis,names)
                    self.assertFalse(QRectF(w.navigator.geometry()).intersects(rect))
                    self.assertTrue(QRectF(w.rect()).contains(rect))
                    for _,_,_,other in labels[j+1:]:
                        self.assertFalse(rect.intersects(other))
                self.assertEqual(len(list(guide_edges(w,q))),8 if q.p else 0)
                self.assertFalse(w.export_image().isNull())
        w.update_option({"grid3D":{"showTicks":False}})
        labels,ticks = axis_layout(w,w.projection(),fm)
        self.assertFalse(ticks)
        self.assertEqual(len(labels),2)
        w.update_option({"grid3D":{"show":False}})
        self.assertEqual(axis_layout(w,w.projection(),fm),([],[]))
        with self.assertRaisesRegex(ValueError,"grid3D.labels"):
            w.update_option({"grid3D":{"labels":10}})

    def test_rotation(self):
        w = self.view(dict(grid3D={"bounds":[[-1,-1,-1],[1,1,1]]},series=[]))
        fm = QFontMetricsF(chart_font(T("font.xs")))
        for yaw,tilt in ((.63,.43),(-.63,.43),(1.78,-.43),(3.95,-1.95),(.8,2.2)):
            for lens in ("perspective","orthographic"):
                w.camera.set_camera(dict(yaw=yaw,tilt=tilt,projection=lens))
                labels,ticks = axis_layout(w,w.projection(),fm)
                self.assertEqual({txt for _,n,txt,_ in labels if n},{"X","Y","Z"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
