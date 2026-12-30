# -*- coding: utf-8 -*-
"""主轴符号、重根处理、分量顺序与协方差。"""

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

    def test_axes(self):
        data = dict(P=[[0,0,0],[8,0,0]],tensors=[[4,2,-1,.001,0,0],[1,1,1,0,0,0]],
                    order=["xx","yy","zz","xy","xz","yz"],basis="world")
        w = self.view(t.single("tensor3D",data,detail=8))
        obj = w._objects[0]
        old = obj.meta["axes"]
        self.assertFalse(old.defined[1].any())
        self.assertAlmostEqual(old.values[0,2],-1.)
        self.assertEqual(len(obj.batches[1].ids),3)
        data["tensors"][0][3]=-.001
        self.assertTrue(w.set_series_data(0,data))
        new = w._objects[0].meta["axes"]
        self.assertEqual(new.changed.tolist(),[0])
        self.assertGreater(new.directions[0,:,0] @ old.directions[0,:,0],.999)
        self.assertFalse(w.export_image().isNull())

    def test_cov(self):
        o = t.uncertainty([[0,0,0]],[np.diag([4,1,0])],counts=[28],factor=2.,
                          ids=["g"],section={"id":"g"}, observations=[[1,0,1]])
        w = self.view(o)
        obj,=w._objects
        np.testing.assert_allclose(obj.meta["lengths"],[[4,2,0]])
        self.assertEqual(len(obj.meta["section"]),96)
        self.assertEqual(obj.batches[0].meta["attributes"]["count"][0],28)
        with self.assertRaisesRegex(ValueError,"半正定"):
            w.set_series_data(0,dict(o["series"][0]["data"],covariance=[np.diag([1,1,-.1])]))
        self.assertIs(obj,w._objects[0])
        with self.assertRaises(ValueError):
            self.view(t.single("tensor3D",dict(P=[[1,2,3]],tensors=[[1,0,0,1,0,1]])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
