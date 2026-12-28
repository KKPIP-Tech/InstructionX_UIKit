# -*- coding: utf-8 -*-
"""轨迹不能跨源连线，暂存期间的关系修订按原始顺序应用。"""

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

    def test_increment_after_source_change(self):
        for queued in (True,False):
            w = self.view(t.single("line3D",[[0,0,0],[3,4,0]],"轨迹"))
            original = w.path_length()
            w.reset_data_source()
            self.assertEqual(w.path_length(),original)
            if queued:
                w.on_ui_deactivated()
                queue = w.data_channel(0,mode="append",capacity=8,first_sequence=1)
                queue.post([[100,0,0]],sequence=1)
                queue.post([[100,1,0]],sequence=2)
                self.assertEqual(w.path_length(),5)
                w.on_ui_activated()
            else:
                with self.assertRaises(ValueError):
                    w.append_series_data(0,[[1,2]],sequence=1,capacity=8)
                self.assertEqual(w.path_length(),5)
                self.assertTrue(w.append_series_data(0,[[100,0,0]],sequence=1,capacity=8))
                self.assertTrue(w.append_series_data(0,[[100,1,0]],sequence=2,capacity=8))
            self.assertEqual(w.path_length(),1.)
            self.assertEqual(w.data_status()["offsets"],{0:0})
            self.assertEqual(w.option()["series"][0]["data"],[[100,0,0],[100,1,0]])

    def test_snapshot_then_append(self):
        w = self.view(t.single("line3D",[[1,2,3],[4,5,6]]))
        w.reset_data_source()
        w.set_series_data(0,[[1,0,1],[2,0,1]])
        w.append_series_data(0,[[2,1,1]],sequence=4,capacity=4)
        self.assertEqual(w.path_length(),2.)

    def test_network_patch(self):
        data = dict(nodes=[dict(id="a",position=[0,0,0]),dict(id="b",position=[0,0,1])],
                    edges=[dict(id="ab",source="a",target="b",weight=2.)])
        w = self.view(t.single("network3D",data))
        w.on_ui_deactivated()
        q = w.data_channel(0,mode="patch",first_sequence=1)
        q.post(dict(base_revision=0,revision=1,patch={"nodes":{"a":{"position":[1,0,0]}}}),sequence=1)
        q.post(dict(base_revision=1,revision=2,patch={"edges":{"ab":{"weight":4}}}),sequence=2)
        w.on_ui_activated()
        result = w.option()["series"][0]["data"]
        self.assertEqual(result["nodes"][0]["position"],[1,0,0])
        self.assertEqual(result["edges"][0]["weight"],4)
        self.assertEqual(w.data_status()["revisions"],{0:2})


if __name__ == "__main__":
    unittest.main(verbosity=2)
