# -*- coding: utf-8 -*-
"""四边形分面、物理坐标、同步步号和变形倍率。"""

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

    def test_element(self):
        p = [[0,0,0],[2,0,0],[2,2,0],[0,2,0]]
        d = dict(P=p,U=[[0,0,.25]]*4,elements=[[0,1,2,3]],stress=[10.],location="element",step=1)
        v = self.view(t.single("deformation3D",d,factor=4))
        batch = v._objects[0].batches[0]
        self.assertEqual(batch.ids.tolist(),[0,0])
        hit = v.item_at(v.project([.5,1,1]))
        self.assertEqual(hit["step"],1)
        self.assertEqual(hit["value"],10.)
        np.testing.assert_allclose(hit["displacement"],[0,0,.25])
        np.testing.assert_allclose(hit["original"],[.5,1,0],atol=1.e-10)
        self.assertAlmostEqual(v.measure(hit,[.5,1,0]),0.)
        with self.assertRaises(ValueError):
            v.set_series_data(0,dict(d,stressStep=0))
        self.assertEqual(v._objects[0].meta["step"],1)
        self.assertTrue(v.update_series(0,{"factor":0.}))
        self.assertAlmostEqual(v._objects[0].batches[0].vertices.sum(axis=2)[0,0],0.)


if __name__ == "__main__":
    unittest.main(verbosity=2)
