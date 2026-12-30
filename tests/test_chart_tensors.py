# -*- coding: utf-8 -*-
"""张量符号、网格变换、退化与增量分解。"""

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


class Cases(unittest.TestCase):
    def chart(self, kind, data, *, options=None, **style):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(dict(animation=False, series=[dict(type=kind, data=data, **style)], **(options or {})))
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_temporal(self):
        rows = [[1,1,4,.001,-2], [2,2,3,0,3], [3,3,-1,0,1]]
        v = self.chart("tensorField", rows, glyph="axes")
        r, = v.series_renderers
        self.assertFalse(r._hits[0][1]["degenerate"])
        self.assertIsNone(r._hits[1][1]["axes"])
        self.assertFalse(r._hits[2][1]["degenerate"])
        old = r.axes.directions.copy()
        v.set_series_data(0, [[1,1,4,-.001,-2], *rows[1:]])
        v._layout_all()
        self.assertEqual(r.axes.changed.tolist(), [0])
        self.assertGreater(np.sum(old[0,:,0]*r.axes.directions[0,:,0]), .999)

    def test_rotated(self):
        source = dict(values=np.broadcast_to([2,0,1], (3,3,3)).copy(),
                      direction=[[0,-1],[1,0]], basis="grid", unit="u")
        v = self.chart("tensorField", source)
        hit = v.probe(-1,1)
        np.testing.assert_allclose(hit["eigenvalues"], [2,1])
        np.testing.assert_allclose(np.abs(hit["axes"][0]), [0,1])
        self.assertEqual(hit["unit"], "u")
        self.assertIsNone(v.probe(1,1))
        with self.assertRaises(ValueError):
            self.chart("tensorField", [[1,2,3]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
