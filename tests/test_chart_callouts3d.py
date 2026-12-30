# -*- coding: utf-8 -*-
"""三维标注在实体前后、镜头翻转与半透明混合时的可见性。"""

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
from PySide6.QtGui import QFontMetricsF
from PySide6.QtCore import QRectF
from InstructionX_UIKit.charts.three.callouts import callouts
from InstructionX_UIKit.charts.three.grid import axis_layout
from InstructionX_UIKit.charts.axes import chart_font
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

    def layout(self, w):
        q = w.projection()
        fm = QFontMetricsF(chart_font(T("font.xs")))
        axis,_ = axis_layout(w,q,fm)
        selected, notes = callouts(w,q,fm,axis)
        for i,(rect,text) in enumerate(notes):
            self.assertGreater(rect.width(),fm.horizontalAdvance(text))
            self.assertTrue(q.plot.contains(rect))
            self.assertFalse(any(rect.intersects(other) for other,_ in notes[:i]))
            self.assertFalse(any(rect.intersects(other) for *_,other in axis))
            self.assertFalse(rect.intersects(QRectF(w.navigator.geometry())))
        return selected, [text for rect,text in notes]

    def test_depth(self):
        a,b = "南区固定观测站 2024", "东区基准点 2025"
        data = dict(nodes=[dict(id=k,position=[0,0,z]) for k,z in ((a,-1),(b,1))])
        w = self.view(t.single("network3D",data,showLabel=True,symbolSize=20,highlightAdjacent=False))
        for mode in ("orthographic", "perspective"):
            w.camera.set_camera(dict(projection=mode))
            w.camera.align("+Z",flip=False)
            self.assertEqual(self.layout(w)[1],[b])
            pos = w.project([0,0,1])
            w._begin(pos,Qt.NoModifier)
            w._finish(pos)
            self.assertIsNotNone(self.layout(w)[0])
            w.camera.align("-Z",flip=False)
            self.assertEqual(self.layout(w),(None,[a]))
            self.assertEqual(w.selected_item()["id"],b)
            for side in ["+X","-X","+Y","-Y"]:
                w.camera.align(side,flip=False)
                selected, notes = self.layout(w)
                self.assertIsNotNone(selected)
                self.assertEqual(set(notes),{a,b})
            self.assertFalse(w.export_image().isNull())

    def test_surface(self):
        nodes = dict(nodes=[dict(id="站点",position=[0,0,0])])
        mesh = dict(V=[[-1,-1,1],[1,-1,1],[0,1,1]],F=[[0,1,2]],values=[0,1,2])
        config = t.single("network3D",nodes,showLabel=True)
        config["series"].append(dict(type="mesh3D",data=mesh,showEdges=False))
        w = self.view(config)
        for mode in ("perspective", "orthographic"):
            w.camera.set_camera({"projection":mode})
            w.camera.align("+Z",flip=False)
            self.assertEqual(self.layout(w)[1],[])
            w.camera.align("-Z",flip=False)
            self.assertEqual(self.layout(w)[1],["站点"])
        w.update_series(1,{"opacity":.4})
        w.camera.align("+Z",flip=False)
        self.assertEqual(self.layout(w)[1],["站点"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
