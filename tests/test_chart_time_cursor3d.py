# -*- coding: utf-8 -*-
"""轨迹游标的采样时刻、尾迹窗口及原始行号。"""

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

    def test_interpolation(self):
        path = [[0,0,0,0],[1,1,0,0],[2,1,1,0],[5,5,0,0],[6,6,0,0]]
        w = self.view(t.single("line3D",path,"轨迹",tail=1,maxTimeGap=1.5,timeCursor=5.5,
                               showSymbol=True,cursorSize=16))
        self.assertEqual(w.path_length(),3.)
        self.assertIsNone(w.path_sample(3))
        self.assertIsNone(w.path_sample(-1))
        self.assertEqual(w.path_sample(.25)["world"],[.25,0,0])
        self.assertEqual(w.path_sample(1)["interpolated"],False)
        self.assertEqual(w.path_sample(5.5)["weights"],[.5,.5])
        edges,marks,probe = w._objects[0].batches
        self.assertEqual(edges.ids.tolist(),[3])
        self.assertEqual(marks.ids.tolist(),[3,4])
        read = w.item_at(w.project([5.5,0,0]))
        self.assertTrue(read["cursor"])
        self.assertEqual(read["time"],5.5)
        self.assertEqual(read["sourceWeights"],[.5,.5])
        self.assertTrue(read["interpolated"])
        w.update_series(0,dict(timeCursor="last"))
        w.append_series_data(0,[[7,7,0,0]],sequence=1,capacity=4)
        self.assertEqual(w.path_sample(6.4)["sourceRows"],[4,5])
        self.assertEqual(w._objects[0].batches[-1].values.tolist(),[7])
        self.assertEqual(w.path_sample(7)["revision"],1)
        self.assertIsNone(w.path_sample(.25))
        with self.assertRaisesRegex(ValueError,"时刻"):
            w.update_series(0,dict(timeCursor=np.nan))
        self.assertEqual(w.option()["series"][0]["timeCursor"],"last")

    def test_gaps(self):
        data = dict(vertices=[[0,0,0,0],[1,1,0,0],[2,2,0,0],None,[4,4,0,0]],offsets=[2])
        w = self.view(t.single("line3D",data,timeCursor=1.5))
        self.assertIsNone(w.path_sample(1.5))
        self.assertIsNone(w.path_sample(3))
        self.assertEqual(w.path_sample(2)["world"],[2.,0.,0.])
        self.assertEqual(len(w._objects[0].batches),1)
        w.update_series(0,dict(timeCursor=4))
        self.assertFalse(w.item_at(w.project([4,0,0]))["interpolated"])
        with self.assertRaisesRegex(ValueError,"maxTimeGap"):
            w.update_series(0,dict(maxTimeGap=-.2))
        with self.assertRaisesRegex(ValueError,"tail"):
            w.update_series(0,dict(tail=1.5))


if __name__ == "__main__":
    unittest.main(verbosity=2)
