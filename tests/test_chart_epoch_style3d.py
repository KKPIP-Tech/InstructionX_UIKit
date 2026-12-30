# -*- coding: utf-8 -*-
"""三维图重连期间修改样式保留图元归属和选区，新流线版本可从头计数。"""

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


    def test_lower_revision_after_style(self):
        data = dict(vertices=[[0,0,0],[1,1,1]], offsets=[0], fieldRevision=10)
        w = self.view(t.single("streamline3D", data, showSeed=True))
        generation = w.data_status()["generation"]
        new = w.reset_data_source()
        w.update_series(0,dict(showSeed=False))
        self.assertEqual(w._objects[0].meta["generation"], generation)
        self.assertTrue(w.set_series_data(0,dict(data,fieldRevision=1)))
        self.assertEqual(w._objects[0].meta["generation"], new)
        with self.assertRaises(ValueError):
            w.set_series_data(0,dict(data,fieldRevision=0))

    def test_selection_tracks_origin(self):
        data = dict(ids=["a","b"],vertices=[[0.,1.,1.,4.],[1.,2.,3.,8.]])
        w = self.view(t.single("scatter3D",data,name="点"))
        self.assertTrue(w.set_series_data(0,data,revision=8))
        p = w.project([0.,1.,1.])
        w._begin(p,Qt.NoModifier)
        w._finish(p)
        self.assertEqual(w.selected_item()["id"], "a")
        w.reset_data_source()
        epoch = w.reset_data_source()
        w.update_series(0,dict(symbolSize=8))
        self.assertEqual(w.selected_item()["revision"],8)
        self.assertTrue(w.update_series(0,dict(data=data)))
        self.assertEqual(w._objects[0].meta["generation"],epoch)
        self.assertIsNone(w.selected_item())


if __name__ == "__main__":
    unittest.main(verbosity=2)
