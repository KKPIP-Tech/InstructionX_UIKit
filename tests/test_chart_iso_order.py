# -*- coding: utf-8 -*-
"""核对等值面近邻、同列、重叠和跨步视图的原始顶点序。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.three.iso_edges import _coordinate_order
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Ordering(unittest.TestCase):
    def test_collisions(self):
        rng = np.random.default_rng(279)
        for n in (781,1024,57235,122004):
            points = rng.uniform(0., 4095., (3,n))
            for axis in range(3):
                points[axis,:n//2] *= 1.e-10
                points[axis,-n//5:] = np.round(points[axis,-n//5:])
                points[:,450:600] = points[:,300:450]
                self.compare(points)
                self.compare(points[:,::-1])
            self.compare(np.ones_like(points))

    def test_same_column(self):
        z,y,x = np.mgrid[0:33,0:24,0:19]
        points = np.vstack((x.ravel(), y.ravel(), z.ravel())).astype(float)
        points[:,::4] += 1.e-13
        points[:,::3] += 1.e-6
        self.compare(points[:,::-1])

    def compare(self, points):
        before = points.copy()
        expected = np.lexsort(points[::-1])
        np.testing.assert_array_equal(_coordinate_order(points), expected)
        np.testing.assert_array_equal(points, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
