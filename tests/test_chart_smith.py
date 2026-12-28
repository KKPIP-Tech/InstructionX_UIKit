# -*- coding: utf-8 -*-
"""复阻抗映射、开短路、参考阻抗与分段。"""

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
from PySide6.QtCore import QPointF
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def view(self, option):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(option)
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_impedance(self):
        v = self.view(t.smith([[1,25,0],[2,25,25],[3,25,50],None,[9,50,0],[20,0,5]],
                              reference=50,maxGap=3,highlight=1))
        r, = v.series_renderers
        self.assertEqual(len(r.runs),3)
        self.assertIsNone(v.project(-50))
        self.assertIsNone(v.unproject(r.center+QPointF(r.radius,0)))
        for z in (25+25j,0j,1-20j,50+0j):
            np.testing.assert_allclose(v.unproject(v.project(z)),[z.real,z.imag],atol=1.e-10)
        selected = v.item_at(v.project([25,25]))
        np.testing.assert_allclose(selected["reflection"],[-.2,.4])
        self.assertEqual(selected["frequency"],2)
        self.assertEqual(selected["rawValue"],[2,25,25])
        with self.assertRaises(ValueError):
            self.view(t.smith([[1,25,0]],reference=0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
