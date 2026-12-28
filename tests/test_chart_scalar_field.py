# -*- coding: utf-8 -*-
"""检查连续场的色标、反演及混合绘制。"""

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
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.intensity import Scale
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Scalar(unittest.TestCase):
    def setUp(self):
        self.chart = ch.ChartWidget()
        self.chart.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(self.chart.close)
        self.chart.resize(610, 410)
        self.chart.set_option({"animation": False, "xAxis": {"type": "value"},
                               "series": [{"type": "scalarField", "name": "s", "unit": "K",
                                           "colorScale": {"min": 0, "max": 100, "show": True,
                                                          "colors": ["navy", "yellow"]}},
                                          {"type": "line", "name": "b", "data": [[0, 1], [1, 1]]}]})
        self.grid = {"x": [0, 1, 2], "y": [0, 1, 2],
                     "values": np.asarray([[99., 99., 99.], [50., 50., 50.], [0., 0., 0.]])}

    def test_atomic(self):
        self.assertTrue(self.chart.submit_frame({"s": self.grid}, sequence=1, timestamp_ns=0))
        self.grid["values"][:] = 1.
        p = self.chart.probe(1, 1)
        self.assertEqual((p["value"], p["unit"], p["fieldRevision"]), (50, "K", 1))
        with self.assertRaises(ValueError):
            self.chart.submit_frame({"s": dict(self.grid, y=[1, 1, 1]), "b": []}, sequence=2, timestamp_ns=1)
        self.assertEqual(self.chart.probe(1, 1)["value"], 50)
        self.assertTrue(self.chart.patch_series_data("s", {
            "blocks": [{"start": [1, 1], "values": np.array([[76.]])}]}, base_revision=1, revision=3))
        self.assertEqual(self.chart.probe(1, 1)["value"], 76)

    def test_scale(self):
        v = np.array([1., 10., 100.])
        valid = np.ones_like(v, bool)
        scale = Scale({"colorScale": {"type": "log"}}, v, valid, ch.default_palette())
        self.assertAlmostEqual(scale.normalize(10.), .5)
        scale = Scale({"colorScale": {"type": "diverging"}}, v, valid, ch.default_palette())
        self.assertEqual(scale.domain, (-100, 100))
        scale = Scale({"colorScale": {"type": "piecewise", "levels": [1., 10., 100.]}},
                      v, valid, ch.default_palette())
        self.assertEqual(scale.normalize(v).tolist(), [0, 1, 1])

    def test_pixels(self):
        c = self.chart
        c.set_series_data(0, self.grid)
        c.show()
        QTest.qWait(75)
        def read():
            frame = c.grab().toImage()
            dpr = frame.devicePixelRatio()
            def sample(y):
                pt = c.primary_coord().map_point(1.3, y) * dpr
                return frame.pixelColor(pt.toPoint())
            return sample(.05), sample(1.95)
        low, high = read()
        self.assertGreater(low.red(), high.red() + 100, (low, high))
        for n in range(5):
            c.set_series_data(0, dict(self.grid, values=self.grid["values"][::-1]))
            QTest.qWait(20)
        low, high = read()
        self.assertLess(low.red() + 100, high.red(), (low, high))
        if c.capabilities()["canvasActive"]:
            self.assertLessEqual(len(c._viewport._layer_images.images), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
