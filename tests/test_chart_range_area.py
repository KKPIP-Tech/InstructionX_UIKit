# -*- coding: utf-8 -*-
"""区间带与实测线的坐标、断点、同帧数据及原生绘制回归。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class RangeBand(unittest.TestCase):
    def setUp(self):
        self.v = ch.ChartWidget()
        self.addCleanup(self.v.close)
        self.v.resize(740, 340)
        self.source = [[0, 40, 55], [1, 42, 56], [2, 43, 57]]
        self.real = [[0, 46], [1, 51], [2, 59]]
        self.v.set_option({"animation": False, "xAxis": {"type": "value"},
                           "tooltip": {"trigger": "axis"}, "legend": {"show": True},
                           "series": [{"type": "rangeArea", "name": "A", "data": self.source,
                                       "upperLineStyle": {"type": "dashed"}},
                                      {"type": "line", "name": "B", "data": self.real}]})
        self.band, self.actual = self.v.series_renderers
        self.coord = self.v.primary_coord()

    def test_reads(self):
        a = self.band._nearest_value(self.coord, 2)
        b = self.actual._nearest_value(self.coord, 2)
        self.assertEqual(a["value"], (43, 57))
        self.assertEqual(b["value"] - a["high"], 2)
        self.assertEqual(self.band.hit_test(self.coord.map_point(1, 49))["index"], 1)
        self.v.set_series_visible("B", False)
        self.assertTrue(self.band.visible)
        self.assertFalse(self.actual.visible)
        self.assertTrue(self.v.set_series_data("A", [[0, -30, 230]]))
        self.assertLessEqual(self.coord.y_axis.vmin, -30)
        self.assertGreaterEqual(self.coord.y_axis.vmax, 230)

    def test_frames(self):
        sequences = []
        for n, step in enumerate([1, 2, 3, 1, 4]):
            change = [[1, 42, 56], [2, 43, 57], [3, 45, 60]]
            frame = {"A": self.source if step == 1 else change, "B": self.real}
            if step >= 3:
                frame = {"A": change[1:] + [[4, 57, 40] if step == 3 else [4, 44, 61]],
                         "B": [[2, 59], [3, 58], [4, 88 if step == 3 else 58]]}
            old = self.v.option()
            if step == 3:
                with self.assertRaisesRegex(ValueError, r"data\[2\]"):
                    self.v.submit_frame(frame, sequence=step, timestamp_ns=n)
                self.assertEqual(self.v.option(), old)
            else:
                result = self.v.submit_frame(frame, sequence=step, timestamp_ns=n)
                self.assertEqual(result, n != 3)
            sequences.append(self.v.data_status()["lastFrame"][0])
        self.assertEqual(sequences, [1, 2, 2, 2, 4])
        self.assertFalse(self.v.set_stream_data([[2, 8, 1]], series="A"))
        self.assertEqual(self.v.option()["series"][0]["data"][-1], [4, 44, 61])

    def test_gaps_and_extremes(self):
        self.v.set_series_data("A", [[0, -2, 0], [1, 0, 0], [2, None, None], [3, 5, 8], [4, 6, 10]])
        self.v._layout_all()
        self.assertEqual(self.band._runs, [(0, 1), (3, 4)])
        self.assertIsNone(self.band._nearest_value(self.coord, 2))
        self.assertIsNone(self.band.hit_test(self.coord.map_point(2, 3)))
        a = np.column_stack((np.arange(20000), np.zeros(20000), np.ones(20000)))
        a[320, 1], a[321, 2] = -500, 690
        self.v.set_series_data("A", a)
        self.v._layout_all()
        run, = self.band._runs
        self.assertTrue({0, 320, 321, 19999}.issubset(run))
        self.assertEqual(tuple(sorted(set(run))), run)
        self.assertLess(len(run), len(a))
        self.assertEqual(self.band._nearest_value(self.coord, 790)["index"], 790)

    def test_viewport(self):
        self.v.setAttribute(Qt.WA_ShowWithoutActivating)
        self.v.show()
        APP.processEvents()
        self.assertFalse(self.v.grab().isNull())
        from InstructionX_UIKit.charts.canvas_map import CanvasComponentsChartViewport
        CanvasComponentsChartViewport._line_models(self.v.series_renderers)
        self.assertGreater(len(self.band.geometry(.5).canvas().commands), 3)
        self.assertTrue(self.v._perf_snapshot()["series_primitives"][0] > 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
