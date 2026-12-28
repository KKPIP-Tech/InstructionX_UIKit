# -*- coding: utf-8 -*-
"""时频窗口四列追加和合并，逐列与整窗重建对照。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from tests.perf.chart_flat_scene import chart_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Window(unittest.TestCase):
    def test_ring(self):
        s = chart_scene("E03","data16")
        w = s.window
        self.addCleanup(w.close)
        src = s.source
        for n in (1, 3, 16, 515, 617):
            s.write(n,n)
            data = w._series[0].data_view()
            self.assertEqual(data.shape,(2048,513))
            self.assertEqual(w.data_status()["offsets"][0],n*4)
            np.testing.assert_equal(data,src.block(n*4,n*4+2048))
            self.assertTrue(np.isnan(data).any())
            self.assertEqual(np.nanmax(data[:,1:]),-2.)
            now = n*4+2047
            hit = w.probe(now,250)
            self.assertEqual(hit["time"],now)
            self.assertEqual(hit["bin"],250)
            self.assertAlmostEqual(hit["value"],float(data[-1,251]))
            self.assertIsNone(w.probe(n*4-1,250))

    def test_heat_shape(self):
        s = chart_scene("E02","view")
        self.addCleanup(s.window.close)
        self.assertEqual(len(s.window._series[0].data_view()),128*64)
        s.window.resize(1420,805)
        s.window._layout_all()
        for i in (1,3,58,125,127,128,187,655):
            s.move(i)
        with self.assertRaises(ValueError):
            chart_scene("E02","both")


if __name__ == "__main__":
    unittest.main(verbosity=2)
