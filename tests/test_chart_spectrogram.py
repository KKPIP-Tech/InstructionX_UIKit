# -*- coding: utf-8 -*-
"""频谱高低端点、滚动修订、缺测及峰值聚合。"""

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
from InstructionX_UIKit.charts.series_spectrum import Spectrum
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Spectra(unittest.TestCase):
    def test_spectrum(self):
        a = np.array([[0., -80, -50], [1., -20, -10], [3., -60, -40]])
        s = dict(type="spectrogram", frequency=[10, 20], data=a, unit="dB", timeStep=1.)
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.set_option(dict(animation=False, series=[s]))
        v.resize(640, 360)
        self.assertIsNone(v.probe(2., 20))
        self.assertEqual(v.probe(1., 15.)["value"], -10)
        pos = v.probe(0., 10.)["pos"]
        hit = v.item_at(pos)
        self.assertEqual((hit["rawValue"], hit["bin"], hit["unit"]), (-80, 0, "dB"))
        self.assertTrue(v.append_series_data(0, [[4., -30, -42]], sequence=4, capacity=3))
        self.assertIsNone(v.probe(0., 20))
        self.assertEqual(v.probe(4., 20.)["value"], -42)
        self.assertTrue(v.patch_series_data(0, {"blocks": [{"start": [2, 2], "values": [[-10.]]}]},
                                           base_revision=1, revision=2))
        self.assertEqual(v.probe(4., 20.)["value"], -10)
        self.assertFalse(ready_image(v).isNull())
        with self.assertRaises(ValueError):
            v.set_series_data(0, [[1, 2, 3], [1, 2, 3]])

    def test_peak(self):
        z = np.full((2048, 512), -100., np.float32)
        z[1127, 190] = -1
        s = Spectrum.read(dict(data=dict(t=np.arange(2048), f=np.arange(512), values=z)))
        peak = s.raster(16, 4, (-.5, -.5, 2047.5, 511.5))
        self.assertEqual(peak.shape, (4, 16))
        self.assertEqual(peak[2, 8], -1)
        self.assertEqual((peak > -20).sum(), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
