# -*- coding: utf-8 -*-
"""负增益半径和极点接缝。"""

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

    def test_radiation(self):
        gain=np.array([[-12.]*5,[-1.,-2.,-3.,-4.,-1.],[-10.]*5])
        o=t.radiation([0,90,180,270,360],[-90,0,90],gain,unit="dBi",mapping="dB",floor=-30,ceiling=0,azimuthCut=90,referenceSphere=True)
        w=self.view(o)
        obj,=w._objects
        self.assertEqual(obj.meta["radius"].shape,(3,4))
        self.assertEqual(len(obj.meta["indices"]),8)
        self.assertTrue((obj.meta["radius"]>=0).all())
        self.assertEqual(obj.meta["cutAzimuth"],90)
        self.assertTrue(w.patch_series_data(0,{"blocks":[{"field":"gain","start":[1,1],"values":[[-.1]]}]},base_revision=0,revision=1))
        self.assertEqual(w._objects[0].meta["peak"],5)
        with self.assertRaises(ValueError):
            w.patch_series_data(0,{"blocks":[{"field":"gain","start":[1,0],"values":[[-9.]]}]},base_revision=1,revision=2)
        self.assertEqual(w.data_status()["revisions"],{0:1})
        self.assertFalse(w.export_image().isNull())

    def test_mask(self):
        w=self.view(t.radiation([0,120,240],[-10,10],np.ones((2,3)),unit="W",mask=[[0,1,0],[0,0,0]],closed=True))
        self.assertFalse(w._objects[0].meta["valid"][0,1])
        self.assertFalse((w._objects[0].meta["indices"]==1).any())


if __name__ == "__main__":
    unittest.main(verbosity=2)
