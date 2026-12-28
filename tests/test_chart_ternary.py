# -*- coding: utf-8 -*-
"""三元相图坐标往返、原值、越界和密度计数。"""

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

    def test_coords(self):
        o=t.ternary([[60,25,15],[0,100,0],[90,10,1],[-1,50,51]],vertices=["A","B","C"],highlight=0)
        self.assertEqual(o["rejected"],[2,3])
        v=self.view(o)
        self.assertIsNone(v.primary_coord())
        for sample in ([60,25,15],[0,100,0],[0,0,100],[100,0,0]):
            np.testing.assert_allclose(v.unproject(v.project(sample)),sample,atol=1.e-10)
        self.assertIsNone(v.project([1,2,3]))
        self.assertIsNone(v.unproject(QPointF(-20,-20)))
        self.assertEqual(v.item_at(v.project([60,25,15]))["components"],[60,25,15])

    def test_dense(self):
        v=self.view(t.ternary([[.2,.3,.5]]*3000,vertices=["x","y","z"],total=1))
        self.assertEqual(v.item_at(v.project([.2,.3,.5]))["count"],3000)
        self.assertEqual(v.series_renderers[0].bins,1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
