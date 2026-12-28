# -*- coding: utf-8 -*-
"""检查动态示例变更数据时网格不随极值改变位置。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from demo.chart_lab.atlas.player import Player
from demo.chart_lab.atlas.catalog import ENTRIES
from InstructionX_UIKit.charts.three.geometry import union
from shiboken6 import delete
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class LiveSpace(unittest.TestCase):
    def test_fixed_axes(self):
        for entry in ENTRIES[:24]:
            with self.subTest(key=entry.key):
                player = Player(entry)
                w = player.widget
                try:
                    w.camera.align("+Z",flip=False)
                    w.resize(835,525)
                    before = w._bounds.copy()
                    origin = w.project([0.,0.,0.])
                    grid = w._grid
                    for elapsed in (1/60,.042,.5,1.,1.5,7.5,9.75):
                        self.assertTrue(player.play(elapsed))
                        np.testing.assert_allclose(w._bounds,before,atol=1.e-10)
                        self.assertAlmostEqual(w.project([0.,0.,0.]).x(),origin.x())
                        self.assertAlmostEqual(w.project([0.,0.,0.]).y(),origin.y())
                        b = union(o.bounds() for o in w._visible())
                        self.assertTrue((b[0]>=before[0]-1.e-9).all(),(b,before))
                        self.assertTrue((b[1]<=before[1]+1.e-9).all(),(b,before))
                        if "bounds" in w._option["grid3D"]:
                            self.assertIs(grid,w._grid)
                finally:
                    delete(w)


if __name__ == "__main__":
    unittest.main(verbosity=2)
