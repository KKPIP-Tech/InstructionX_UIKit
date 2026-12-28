# -*- coding: utf-8 -*-
"""规则场的标定、反向、遮罩、剖面长度与探针。"""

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
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Fields(unittest.TestCase):
    def test_reference(self):
        axis = np.linspace(-1, 1, 513)
        x, y = np.meshgrid(axis, axis)
        axes = dict(x=axis, y=axis)
        s = Field.read(dict(**axes, values=20 + 60*np.exp(-4*(x*x + y*y))))
        v = Field.read(dict(**axes, U=-y, V=x), 2)
        self.assertEqual(s.probe(0, 0)["value"], 80)
        self.assertEqual(v.probe(0, 0)["value"], [0., 0.])
        self.assertEqual(v.probe(1, 0)["value"], [0., 1.])
        self.assertIsNone(v.probe(1.0001, 0))

    def test_calibration(self):
        s = Field.read({"x": [3, 2, 0], "y": [2, 0], "direction": [[0, -1], [1, 0]],
                        "values": [[5, 4, 2], [3, 2, 0]], "unit": "K"})
        self.assertEqual(s.bounds(), [[-2, 0], [0, 3]])
        self.assertAlmostEqual(s.probe(-1, 1)["value"], 2)
        self.assertEqual(s.probe(0, 0)["dataIndex"], 5)
        self.assertEqual(s.probe(-2, 3)["dataIndex"], 0)
        self.assertEqual(s.probe(-2, 3)["unit"], "K")
        c = Field.read({"spacing": [2, 3], "location": "cell", "values": [[1, 2], [3, 4]]})
        self.assertEqual(c.bounds(), [[0, 0], [4, 6]])
        self.assertEqual(c.probe(0, 0)["value"], 1)

    def test_mask(self):
        s = Field.read({"values": [[0, 1], [2, np.nan]], "mask": [[0, 0], [1, 0]]})
        self.assertIsNone(s.probe(.5, .5))
        self.assertEqual(s.probe(0, 0)["value"], 0)
        self.assertEqual(s.probe(.5, .5, renormalize=True)["value"], .5)
        self.assertIsNone(s.probe(0, 1, "nearest"))
        with self.assertRaises(ValueError):
            Field.read({"values": [[1, 2], [3, 4]], "y": [0, 0]})

    def test_profile(self):
        s = Field.read(np.arange(36).reshape(6, 6))
        distances, points, profile = s.section([[0, 0], [3, 4], [5, 4]], .5)
        self.assertEqual(len(points), 15)
        self.assertEqual(distances[-1], 7)
        self.assertEqual(profile[10], 27)
        self.assertEqual(profile[-1], 29)


if __name__ == "__main__":
    unittest.main(verbosity=2)
