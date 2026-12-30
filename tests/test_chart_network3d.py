# -*- coding: utf-8 -*-
"""拓扑、拾取、分组和稳定选择。"""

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

    data = dict(nodes=[dict(id=k,position=[i%2,i//2,0],group=i//2, fixed=i==0)
                       for i,k in enumerate("abcd")],
                edges=[dict(id="ab",source="a",target="b"),dict(id="bc",source="b",target="c"),
                       dict(id="cc",source="c",target="c")])

    def test_pick(self):
        w=self.view(t.single("network3D",self.data,symbolSize=14.))
        hit=w.item_at(w.project([.5,0,0]))
        self.assertEqual(hit["role"],"edge")
        self.assertEqual(hit["endpoints"],["a","b"])
        a=w.project([0,0,0])
        self.assertTrue(w.item_at(a)["fixed"])
        w._begin(a,Qt.NoModifier)
        w._finish(a)
        self.assertEqual(w._selected["id"],"a")
        before=w._objects[0].batches[-1]
        self.assertLess(before.colors[3,3],before.colors[1,3])
        self.assertTrue(w.patch_series_data(0,{"edges":{"ab":{"weight":4}}},
                                             base_revision=0,revision=1))
        self.assertEqual(w._selected["id"],"a")
        np.testing.assert_allclose(before.vertices,w._objects[0].batches[-1].vertices)
        with self.assertRaises(ValueError):
            w.patch_series_data(0,{"edges":{"ab":{"target":"x"}}},base_revision=1,revision=2)
        self.assertEqual(w.data_status()["revisions"],{0:1})
        self.assertTrue(w.update_series(0,{"bundle":.8,"collapsedGroups":[0]}))
        self.assertEqual(len(w._objects[0].batches[-1].ids),3)
        self.assertEqual(w._selected["members"],["a","b"])
        self.assertTrue(w.update_series(0,{"collapsedGroups":[]}))
        self.assertEqual(len(w._objects[0].batches[-1].ids),4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
