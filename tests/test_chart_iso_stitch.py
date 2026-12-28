# -*- coding: utf-8 -*-
"""鞍点、缺口、网格边界与连续局部修订的轮廓。"""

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
from InstructionX_UIKit.charts.isolines import Contours

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Tiles(unittest.TestCase):
    def test_saddles(self):
        rng = np.random.default_rng(231)
        a = rng.integers(-2,3,(54,49)).astype(float)
        mask = rng.uniform(size=a.shape)<.04
        levels = [-1.,0.,.5,1.]
        contour = Contours(9)
        for ix in range(4):
            a[9,19] += .25
            mask[18,18] = not mask[18,18]
            f = Field.read(dict(values=a,mask=mask,direction=[[0.,-1.],[1.,0.]]))
            result = contour.extract(f,levels)
            fresh = Contours(9).extract(f,levels)
            self.assertEqual(contour.changed,5 if ix else 36)
            for k in levels:
                self.assertEqual(len(result[k]),len(fresh[k]))
                for p,q in zip(result[k],fresh[k]):
                    np.testing.assert_array_equal(p,q)
                    self.assertTrue(np.all(np.any(p[1:]!=p[:-1],axis=1)))

    def test_partial(self):
        f = Field.read(dict(values=[[2,-1,3],[-1,1,-2],[2,-3,1]]))
        a = Contours(3).extract(f,[0.])[0.]
        for path in a:
            for x,y in path:
                self.assertTrue(x==int(x) or y==int(y))
                self.assertAlmostEqual(float(f.sample(x,y)[0]),0.)
        self.assertEqual(sum(len(path)-1 for path in a),8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
