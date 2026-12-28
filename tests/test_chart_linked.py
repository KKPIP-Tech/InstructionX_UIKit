# -*- coding: utf-8 -*-
"""共享视窗、游标、防递归和双图数据校验。"""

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

    def test_pair(self):
        o = t.price_volume(["0","1","2"], [[1,2,0,3],None,[4,4,3,5]], [1,None,2],names=["p","v"])
        pair = t.linked_charts(*o)
        self.addCleanup(pair.close)
        a,b = pair.top,pair.bottom
        signals = []
        pair.cursor_changed.connect(signals.append)
        self.assertTrue(a.set_cursor(1))
        self.assertEqual(b._links.cursor,1)
        b.set_cursor(None)
        self.assertIsNone(a._links.cursor)
        self.assertEqual(len(signals),2)
        b.set_view_range(1,2)
        self.assertEqual(a._links.bounds,(1,2))
        top,bottom = [cfg["series"][0]["data"] for cfg in o]
        self.assertTrue(pair.set_data(top,bottom,revision=3))
        self.assertFalse(pair.set_data(top,bottom,revision=2))
        with self.assertRaises(ValueError):
            pair.set_data(top,[None]*3,revision=4)
        self.assertEqual(a.data_status()["revisions"],{0:3})
        self.assertEqual(b.data_status()["revisions"],{0:3})
        pair.set_options(*o,preserve=True)
        self.assertEqual(a._links.bounds,(1,2))
        self.assertEqual(a._links.bounds,b._links.bounds)
        pair.on_ui_deactivated()
        self.assertFalse(a._ui_active or b._ui_active)


if __name__ == "__main__":
    unittest.main(verbosity=2)
