# -*- coding: utf-8 -*-
"""倒序数值轴仍须显示六边形密度桶，并保留原始样本顺序和权重。"""

from itertools import product
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.charts import ChartWidget, hex_project
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class HexAxes(unittest.TestCase):
    def test_domains(self):
        # 含上下边界、同桶重复值、窗口之外和脏样本。
        points = np.array([[0, 1, 11], [2, 3, 1], [3, 5, 9], [-1, 4, 5],
                           [8, 4, 13], [2, 3, 2], [np.nan, 3, 100], [2, 6, 17]])
        w = ChartWidget()
        self.addCleanup(delete, w)
        w.resize(872, 514)
        for x, y in product(((0, 8), (8, 0)), ((1, 5), (5, 1))):
            with self.subTest(x=x, y=y):
                w.set_option(dict(animation=False, xAxis=dict(min=x[0], max=x[1]),
                                  yAxis=dict(min=y[0], max=y[1]),
                                  series=[dict(type="hexbin", data=points)]))
                w._layout_all()
                layer, = w.series_renderers
                c = w.primary_coord()
                self.assertEqual((layer.count, layer.total), (5, 36))
                self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"], [0, 1, 2, 4, 5])
                self.assertEqual(w._perf_snapshot()["series_geometry"][0]["visible_rows"], 5)
                self.assertIsNone(layer._hits.order)
                groups = w.export_data("summary")["series"][0]["data"]
                self.assertEqual(sorted(int(i) for h in groups for i in h["sourceIndices"]), [0, 1, 2, 4, 5])
                self.assertEqual(sum(h["weight"] for h in groups), 36)
                hit = w.item_at(c.map_point(2, 3))
                self.assertEqual(hit["weight"], 3)
                np.testing.assert_array_equal(hit["sourceIndices"], [1, 5])
                selection = QRectF(c.map_point(1, 2), c.map_point(2.6, 3.6)).normalized()
                self.assertEqual([r["dataIndex"] for r in layer.selected_in(selection)], [1, 5])
                self.assertTrue(w.set_view_range(1, 3))
                w._layout_all()
                self.assertEqual((layer.count, layer.total), (3, 12))
                self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"], [1, 2, 5])
                self.assertEqual(c.x_axis.vmin > c.x_axis.vmax, x[0] > x[1])
                self.assertTrue(w.set_series_data(0, [[9, 3, 5]]))
                w._layout_all()
                self.assertEqual((layer.count, layer.total), (0, 0))
                self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"], [])
                self.assertIsNone(w.item_at(c.map_point(2, 3)))

    def test_full_domain(self):
        # 正序和降序使用相同的闭区间，投影位置和顺序独立于原始行号。
        w = ChartWidget()
        self.addCleanup(delete, w)
        w.resize(872, 514)
        data = [[8, 4, 13], [0, 1, 11], [2, 3, 1], [3, 5, 9], [2, 3, 2]]
        for x, y in product(((0, 8), (8, 0)), ((1, 5), (5, 1))):
            w.set_option(dict(animation=False, xAxis=dict(min=x[0], max=x[1]),
                              yAxis=dict(min=y[0], max=y[1]), series=[dict(type="hexbin", data=data)]))
            row, = w.export_data("visible")["series"]
            self.assertEqual(row["sourceIndices"], list(range(len(data))))
            row["data"][0][2] = 9999
            self.assertEqual(w.export_data()["series"][0]["data"][0][2], 13)
            groups, = w.export_data("summary")["series"]
            self.assertEqual(sum(h["count"] for h in groups["data"]), 5)

    def test_parallel(self):
        # 一块所有样本都在窗口，另一块部分越界，拼回后逐行校验所属桶。
        count = 2 * 131072
        data = np.random.default_rng(713).random((count, 3))
        data[count // 2::7, 1] += 1.
        mask = data[:, 1] <= 1
        axes = ((1., 0., False), (1., 0., False))
        with patch.object(hex_project, "_WORKERS", 2):
            on, (q, r, codes, keys, counts, totals) = hex_project.group(data, axes, 810, 410, 12)
        np.testing.assert_array_equal(on, np.flatnonzero(mask))
        self.assertEqual(counts.sum(), mask.sum())
        self.assertAlmostEqual(totals.sum(), data[mask, 2].sum())
        a, b = hex_project.hex_grid((1 - data[mask, 0]) * 810, data[mask, 1] * 410, 12)
        locations = np.searchsorted(keys, codes)
        np.testing.assert_array_equal(q[locations], a)
        np.testing.assert_array_equal(r[locations], b)


if __name__ == "__main__":
    unittest.main(verbosity=2)
