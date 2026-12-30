# -*- coding: utf-8 -*-
"""闭合参数面绕序与封口、带状缺口和滚动谱切片。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three.geometry import build_object
from InstructionX_UIKit.charts.three import templates as t
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_closed(self):
        theta = np.arange(8)*np.pi/4
        ring = np.column_stack((np.cos(theta), np.sin(theta), np.zeros(8)))
        w = self.view(t.parametric([ring, ring+[0., 0., 1.]], closed_u=True, cap_ends=True, showEdges=True))
        triangles, edges = w._objects[0].batches
        self.assertEqual(len(triangles.ids), 32)
        self.assertEqual(len(edges.ids), 24)
        self.assertFalse(w.export_image().isNull())

    def test_ribbon(self):
        a = np.column_stack((np.arange(4), np.zeros((4, 2))))
        b = a+[0, 1, 0]
        b[2] = np.nan
        w = self.view(t.ribbon(a, b))
        self.assertEqual(len(w._objects[0].batches[0].ids), 2)
        w.append_series_data(0, np.array([[[4, 0, 0], [4, 1, 0]]], float), sequence=1, capacity=5)
        self.assertEqual(len(w._objects[0].batches[0].ids), 4)
        self.assertAlmostEqual(w.path_length(), 2.)

    def test_waterfall(self):
        w = self.view(t.waterfall([10, 20, 30], [1, 4], [[1, 4, 1], [3, 1, 8]], spacing=1.5, showPeaks=True))
        self.assertIsNone(w.spectrum(2))
        np.testing.assert_array_equal(w.spectrum(4)["values"], [3, 1, 8])
        w.append_series_data(0, [[5., 2., 4., 7.]], sequence=1, capacity=2)
        self.assertIsNone(w.spectrum(1))
        self.assertEqual(w.spectrum(5)["values"][1], 4.)
        w.update_series(0, {"selectedTime": 4})
        w.show()
        QTest.qWait(80)
        self.assertFalse(w.export_image().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
