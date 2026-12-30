# -*- coding: utf-8 -*-
"""点选随源标识、数据代次和视角变化。"""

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


    def select(self,w,xyz):
        p=w.project(xyz)
        w._begin(p,Qt.NoModifier)
        w._finish(p)
        return w.selected_item()

    def test_move_then_change_axes(self):
        a = dict(ids=["a","b"],vertices=[[0.,1.,1.,4.],[1.,2.,3.,8.]])
        b = dict(ids=["b","a"],vertices=[[2.,3.,4.,3.],[0.,0.,2.,5.]])
        w = self.view(t.single("scatter3D",a,name="点"))
        self.assertEqual(self.select(w,[0.,1.,1.])["id"],"a")
        self.assertTrue(w.set_series_data(0,b,revision=4))
        hit = w.selected_item()
        self.assertEqual((hit["id"],hit["value"],hit["revision"],hit["dataIndex"]),("a",5.,4,1))
        self.assertEqual(hit["world"],[0.,0.,2.])
        hit["world"][2]=7.
        for face in ("+Z","-Z","+X","-Y"):
            w.camera.align(face,flip=False)
            selected = w.selected_item()
            self.assertEqual(selected["world"],[0.,0.,2.])
            self.assertEqual(selected["cameraRevision"],w.camera.revision)
            self.assertAlmostEqual(selected["depth"],w.projection().project([0,0,2])[2])
        self.assertFalse(w.set_series_data(0,a,revision=3))
        self.assertEqual(w.selected_item(),selected)
        w.update_series(0,dict(data=[dict(id="a",value=[0.,0.,1.,2.])]))
        self.assertEqual(w.selected_item()["dataIndex"],0)
        w.reset_data_source()
        self.assertTrue(w.submit_frame({"点":a},sequence=1,timestamp_ns=1))
        self.assertIsNone(w.selected_item())

    def test_hidden_filtered_and_anonymous(self):
        for data,replacement in (([[0.,0.,0.]],[[0.,0.,1.]]),
                                 ([dict(id=5,value=[0.,0.,0.])],[dict(id=2,value=[0.,0.,1.])]),
                                 ([[0.,0.,0.,2.,12.,4.]],[[0.,0.,1.,1.,0.,4.]])):
            w = self.view(t.single("scatter3D",data))
            self.assertIsNotNone(self.select(w,[0.,0.,0.]))
            self.assertTrue(w.set_series_data(0,replacement))
            self.assertIsNone(w.selected_item())
        w = self.view(t.bubble([(1,0.,0.,0.,4.)]))
        self.assertIsNotNone(self.select(w,[0.,0.,0.]))
        w.update_series(0,dict(visible=False))
        self.assertIsNone(w.selected_item())

    def test_id_errors_are_atomic(self):
        w = self.view(t.single("scatter3D",[[0.,0.,0.]]))
        for ids in ([1.],[1,1],[1,None],[1,np.nan]):
            with self.assertRaisesRegex(ValueError,"ID"):
                w.set_series_data(0,dict(vertices=[[1.,0.,0.],[2.,0.,0.]],ids=ids))
            self.assertEqual(w.option()["series"][0]["data"],[[0.,0.,0.]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
