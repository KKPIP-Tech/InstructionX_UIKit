# -*- coding: utf-8 -*-
"""三角网格插值、可见面、孔洞及局部换值。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.field_data import Field
from InstructionX_UIKit.charts import templates as t
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class MeshTest(unittest.TestCase):
    def setUp(self):
        self.view = ch.ChartWidget()
        self.addCleanup(self.view.close)
        self.d = dict(P=[[0, 0], [1, 0], [0, 1], [1, 1]], F=[[0, 1, 2], [1, 3, 2]],
                      values=np.array([0., 2., 3., 5.]), unit="Pa")
        self.view.set_option(dict(animation=False, series=[dict(type="meshField", data=self.d)]))

    def test_probe(self):
        v = self.view
        a = v.probe(.2, .6)
        self.assertAlmostEqual(a["value"], 2.2)
        self.assertEqual(a["unit"], "Pa")
        self.assertEqual(v.item_at(a["pos"])["faceIndex"], 0)
        self.assertEqual(v.probe(.5, .5)["faceIndex"], 1)
        self.assertIsNone(v.probe(-.2, .6))
        before = v.series_renderers[0]._index
        self.assertTrue(v.patch_series_data(0, {"blocks": [{"start": [1], "values": [4.]}]},
                                            base_revision=0, revision=1))
        self.assertAlmostEqual(v.probe(.2, .6)["value"], 2.6)
        self.assertIs(before, v.series_renderers[0]._index)
        self.assertTrue(v.set_series_data(0, dict(self.d, location="cell", values=[7, np.nan]), revision=2))
        self.assertAlmostEqual(v.probe(.2, .6)["value"], 7)
        self.assertIsNone(v.probe(.7, .7)["value"])
        self.assertFalse(ready_image(v).isNull())

    def test_reject(self):
        for f in ([[1, 1, 3]], [[0, 1, 2], [3, 1, 2]], [[0, 1, 2], [2, 1, 0]], [[1, 2, 4]]):
            with self.assertRaises(ValueError):
                self.view.set_series_data(0, dict(self.d, F=f), revision=1)
        self.assertAlmostEqual(self.view.probe(.1, .1)["value"], .5)
        self.view.set_series_data(0, dict(self.d, F=[[0, 1, 2]]), revision=1)
        self.assertIsNone(self.view.probe(.9, .9))


if __name__ == "__main__":
    unittest.main(verbosity=2)
