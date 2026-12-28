# -*- coding: utf-8 -*-
"""检查平面拓扑复用与反轴、旋转、遮罩和线距失效。"""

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

    def test_reuse(self):
        mask = np.zeros((5,7),bool)
        x = np.linspace(-4.,4.,7)
        y = np.linspace(-1.,1.,5)
        z = np.arange(35,dtype=float).reshape(5,7)
        data = dict(x=x,y=y,values=z,mask=mask)
        w = self.view(t.single("surface3D",data,"面"))
        layer = w._objects[0].meta["_gridLayout"]
        self.assertFalse(layer.faces.flags.writeable)
        self.assertTrue(w.set_series_data("面",dict(data,values=z+7)))
        self.assertIs(w._objects[0].meta["_gridLayout"],layer)
        self.assertEqual(w._objects[0].batches[0].vertices[0,0,2],7.)
        for key,value in (("x",x[::-1]),("y",y[::-1]),("origin",[1,2]),
                          ("direction",[[0,1],[-1,0]]),("mask",z==23)):
            data[key] = value
            self.assertTrue(w.set_series_data("面",data))
            obj = w._objects[0]
            self.assertIsNot(obj.meta["_gridLayout"],layer)
            layer = obj.meta["_gridLayout"]
            other = self.view(t.single("surface3D",data,"面"))
            for a,b in zip(obj.batches,other._objects[0].batches,strict=True):
                np.testing.assert_equal(a.vertices,b.vertices)
                np.testing.assert_equal(a.ids,b.ids)
                np.testing.assert_equal(a.colors,b.colors)
        w.update_series("面",dict(interval=3))
        self.assertLess(len(w._objects[0].meta["_gridLayout"].pairs),len(layer.pairs))
        with self.assertRaises(ValueError):
            w.update_series("面",dict(interval=3.0))
        w.update_series("面",dict(showEdges=False))
        self.assertIsNone(w._objects[0].meta["_gridLayout"].pairs)

    def test_flat_and_masked(self):
        z = np.arange(12).reshape(3,4)
        w = self.view(t.single("surface3D",dict(Z=z),"面",flatShading=True))
        for mask in (z>=0,z==0,z<0):
            self.assertTrue(w.set_series_data("面",dict(Z=z,mask=mask)))
            self.assertEqual(len(w._objects[0].meta["_gridLayout"].faces),
                             0 if mask.all() else 10 if mask.any() else 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
