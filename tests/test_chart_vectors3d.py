# -*- coding: utf-8 -*-
"""零向量、等长模式、层筛选和坏帧回滚。"""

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

    def test_zero(self):
        data=dict(P=[[0,0,0],[1,0,1],[1,1,2]],U=[[0,0,0],[0,2,0],[4,0,0]],ids=["z","y","x"])
        w=self.view(t.single("vectorField3D",data,equalLength=True,length=.5))
        obj,=w._objects
        self.assertEqual(obj.meta["zeroRows"].tolist(),[0])
        zero,shaft,heads=obj.batches
        self.assertEqual(zero.ids[0],"z")
        self.assertEqual(len(heads.vertices),12)
        np.testing.assert_allclose(np.linalg.norm(np.diff(shaft.vertices,axis=1),axis=2),.5)
        np.testing.assert_allclose(shaft.values,[[0,2,0],[4,0,0]])
        with self.assertRaises(ValueError):
            w.set_series_data(0,dict(data,U=[[0,1,2]]))
        self.assertIs(w._objects[0],obj)
        self.assertTrue(w.update_series(0,dict(layers=[2])))
        self.assertEqual(w._objects[0].batches[0].ids.tolist(),["x"])
        self.assertFalse(w.export_image().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
