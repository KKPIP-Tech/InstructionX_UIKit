# -*- coding: utf-8 -*-
"""六边形密度的可见权重与逐样本命中。"""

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
from PySide6.QtCore import QRectF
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

    def test_bins(self):
        a = np.random.default_rng(428).uniform(0., 1., (60000, 3))
        v = self.chart("hexbin", a, radius=20)
        r, = v.series_renderers
        self.assertEqual(r.count, len(a))
        self.assertAlmostEqual(r.total, a[:, 2].sum())
        self.assertEqual(len(np.unique(np.concatenate([b["sourceIndices"] for _, b in r._hits]))), len(a))
        self.assertTrue(v.set_view_range(.25, .5))
        v._layout_all()
        keep = (a[:, 0]>=.25) & (a[:, 0]<=.5)
        self.assertEqual(r.count, int(keep.sum()))
        self.assertAlmostEqual(r.total, a[keep, 2].sum())
        rect = QRectF(r._coord.map_point(.34, .52), r._coord.map_point(.41, .35))
        subset = r.selected_in(rect)
        selected = (a[:, 0]>=.34) & (a[:, 0]<=.41) & (a[:, 1]>=.35) & (a[:, 1]<=.52)
        np.testing.assert_equal(np.flatnonzero(selected), [hit["dataIndex"] for hit in subset])
        center = next(b["pos"] for _, b in r._hits if r._coord.plot.contains(b["pos"]))
        info = v.item_at(center)
        self.assertAlmostEqual(info["weight"], a[info["sourceIndices"], 2].sum())
        with self.assertRaises(ValueError):
            v.set_series_data(0, [[0, 0, -1]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
