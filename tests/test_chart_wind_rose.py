# -*- coding: utf-8 -*-
"""风玫瑰累计频率、方向、静风和换数越界。"""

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

    def test_bins(self):
        o = t.wind_rose(["N","E","S","W"],{"a":[1,2,3,4],"b":[3,3,4,5]},calm=3,maximum=12)
        v = self.view(o)
        self.assertEqual(o["total"],28.)
        c = v.primary_coord()
        self.assertEqual(v.item_at(c.map_point(1,3))["direction"],"E")
        self.assertEqual(v.item_at(c.map_point(3,8))["total"],9)
        self.assertEqual(v.item_at(c.map_point(0,.5))["calm"],3)
        with self.assertRaises(ValueError):
            v.submit_frame({"a":[9]*4,"b":[4]*4},sequence=1,timestamp_ns=1)
        self.assertEqual(v.item_at(c.map_point(1,1))["band"],"a")


if __name__ == "__main__":
    unittest.main(verbosity=2)
