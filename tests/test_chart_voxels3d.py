# -*- coding: utf-8 -*-
"""离散类别、空单元、局部更新与裁切。"""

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

    def test_exposed(self):
        w=self.view(t.single("voxel3D",[[1,0,0,0],[2,0,0,0]],showEdges=True))
        a,b=w._objects[0].batches
        self.assertEqual(len(a.ids),20)
        self.assertEqual(len(b.ids),20)
        h=w.item_at(w.project([2,0,0]))
        self.assertEqual(h["value"],0)
        self.assertFalse(h["interpolated"])
        self.assertEqual(h["voxel"],[2,0,0])
        self.assertTrue(w.patch_series_data(0,{"remove":[[2,0,0]]},base_revision=0,revision=1))
        self.assertEqual(len(w._objects[0].batches[0].ids),12)
        self.assertTrue(w.patch_series_data(0,{"voxels":[[2,0,0,3],[9,9,9,1]]},base_revision=1,revision=2))
        self.assertTrue(w.patch_series_data(0,{"voxels":[[2,0,0,4]]},base_revision=2,revision=3))
        self.assertEqual(w._objects[0].meta["rebuilt"],0)
        with self.assertRaises(ValueError):
            w.patch_series_data(0,{"remove":[[0,0,0]]},base_revision=3,revision=4)
        self.assertEqual(w.data_status()["revisions"],{0:3})
        w.update_series(0,dict(threshold=[0,2],excludeBoxes=[[[8,8,8],[10,10,10]]]))
        self.assertEqual(w._objects[0].meta["visible"],1)
        self.assertEqual(len(w._objects[0].batches[0].ids),12)

    def test_labels(self):
        rows=[[1,0,0,"x"],[2,0,0,"y"]]
        w=self.view(t.single("voxel3D",{"voxels":rows,"spacing":[1.,2.,3.]},
                             categories={"x":"red","y":"green"},showCategories=["y"]))
        h=w.item_at(w.project([2,0,0]))
        self.assertEqual(h["value"],"y")
        self.assertEqual(h["id"],(2,0,0))
        self.assertEqual(h["dataIndex"],1)
        self.assertFalse(w.export_image().isNull())
        with self.assertRaises(ValueError):
            w.update_series(0,dict(threshold=[1,3]))
        with self.assertRaises(ValueError):
            w.set_option(t.single("voxel3D",[[1.1,2,3,0]]))
        with self.assertRaises(ValueError):
            w.set_option(t.single("voxel3D",[[1,2,3,0],[1,2,3,1]]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
