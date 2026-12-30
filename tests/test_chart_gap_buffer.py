# -*- coding: utf-8 -*-
"""数值和类目轴连续区段按真实源索引逐段绘制。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QRectF
import numpy as np
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Segments(unittest.TestCase):
    def check_array(self,axis):
        from InstructionX_UIKit.charts.canvas_viewport import CanvasLineChartViewport
        from InstructionX_UIKit.charts.sampling import _line_sample_indices, bucket_count
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(790,450)
        y = np.sin(np.arange(20000)*.023)
        y[800:910] = np.nan
        y[13601:13605] = [np.inf,-np.inf,1.9,-1.9]
        w.set_option(dict(animation=False, xAxis=dict(type=axis), yAxis=dict(min=-2,max=2),
                          series=[dict(type="line",showSymbol=False,data=y)]))
        w._layout_all()
        renderer = w._series[0]
        class Port:
            _chart = w
        self.assertTrue(CanvasLineChartViewport.layout_line(Port(),renderer,QRectF(w.rect())))
        indices = _line_sample_indices(y,bucket_count(w.primary_coord().plot.width()))
        np.testing.assert_equal(renderer._data_indices,indices)
        self.assertEqual(renderer._segmented_geometry[0].shape,indices.shape)
        self.assertEqual(w._perf_snapshot()["screen_points"],np.isfinite(y[indices]).sum())
        self.assertIsNone(renderer.value_at_index(820))
        pos = w.primary_coord().map_point(13603,1.9)
        self.assertEqual(renderer.hit_test(pos)["dataIndex"],13603)
        renderer._ensure_legacy_geometry()
        self.assertIsNone(renderer._segmented_geometry)
        self.assertEqual([int(i) for i,p in zip(indices,renderer._points) if p is None],
                         indices[~np.isfinite(y[indices])].tolist())
        self.assertEqual(renderer.hit_test(pos)["dataIndex"],13603)

    def test_value(self):
        self.check_array("value")

    def test_category(self):
        self.check_array("category")


if __name__ == "__main__":
    unittest.main(verbosity=2)
