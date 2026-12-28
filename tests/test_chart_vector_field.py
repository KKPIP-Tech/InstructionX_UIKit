# -*- coding: utf-8 -*-
"""旋转场、离散测站、屏幕密度及关联帧真实性。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Vectors(unittest.TestCase):
    def setUp(self):
        self.v = ch.ChartWidget()
        self.addCleanup(self.v.close)
        self.v.resize(820, 300)
        self.v.set_option({"animation": False, "series": [
            {"type": "scalarField", "name": "a", "frameGroup": "grid"},
            {"type": "vectorField", "name": "b", "frameGroup": "grid", "unit": "m/s"}]})

    def test_frame(self):
        axis = np.linspace(-1, 1, 513)
        x, y = np.meshgrid(axis, axis)
        frame = {"a": dict(x=axis, y=axis, values=20 + 60*np.exp(-4*(x*x+y*y))),
                 "b": dict(x=axis, y=axis[::-1], values=np.stack((-y, x), axis=-1)[::-1])}
        self.assertTrue(self.v.submit_frame(frame, sequence=1, timestamp_ns=1))
        self.assertEqual(self.v.probe(0, 0, series="a")["value"], 80)
        self.assertEqual(self.v.probe(1, 0, series="b")["value"], [0., 1.])
        self.assertEqual(self.v.probe(0, 0, series="b")["value"], [0., 0.])
        self.assertFalse(self.v.submit_frame({"a": frame["a"]}, sequence=2, timestamp_ns=2))
        vectors = self.v.series_renderers[1]
        self.assertGreater(len(vectors._arrows), 5)
        self.assertLess(len(vectors._arrows), 1000)
        self.assertEqual(self.v.probe(1, 0, series="b")["fieldRevision"], 1)

    def test_direction(self):
        self.v.set_series_data("b", [[0, 0, 0, 0], [1, 1, 1, 1], [3, 3, 0, 1]])
        self.v._layout_all()
        arrows = self.v.series_renderers[1]._arrows
        self.assertEqual(len(arrows), 2)
        _, _, delta = arrows[0]
        plot = self.v.primary_coord().plot
        self.assertAlmostEqual(delta.x() / -delta.y(), plot.width() / plot.height())
        self.assertIsNone(self.v.probe(2, 2, series="b"))
        self.assertEqual(self.v.probe(0, 0, series="b")["value"], [0, 0])
        self.assertEqual(arrows[-1][2].x(), 0)
        self.assertLess(arrows[-1][2].y(), 0)

    def test_basis(self):
        self.v.set_series_data("b", dict(direction=[[0, -1], [1, 0]], basis="grid",
                                          values=np.broadcast_to([1., 0.], (2, 2, 2))))
        self.assertEqual(self.v.probe(-.5, .5, series="b")["value"], [0., 1.])
        with self.assertRaises(ValueError):
            self.v.set_series_data("b", dict(values=np.zeros((3, 3, 3))))


if __name__ == "__main__":
    unittest.main(verbosity=2)
