# -*- coding: utf-8 -*-
"""变量对、空系数、箱体与散点跨层对齐。"""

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

    def test_cells(self):
        o = t.correlation(["a","b"], [[0,0,1],[0,1,0],[1,0,None],[1,1,-.5]])
        v = self.view(o)
        r, = v.series_renderers
        a,b = [v.item_at(r._hits[i][1]["pos"]) for i in (1,2)]
        self.assertTrue(a["valid"])
        self.assertEqual(a["variables"],["a","b"])
        self.assertFalse(b["valid"])
        self.assertIsNone(b["value"])
        with self.assertRaises(ValueError):
            self.view(t.correlation(["a"],[[0,0,1.1]]))

    def test_groups(self):
        o = t.raincloud([dict(name=s,density=[[0,0],[2,1],[4,0]],samples=[1,2,3],box=[1,1.5,2,2.5,3])
                         for s in ["a","b"]],names=("A","B","C"))
        v = self.view(o)
        density, boxes, dots = v.series_renderers
        for i, (path,*_) in enumerate(density._shapes):
            middle = boxes._items[i]["cx"]
            self.assertAlmostEqual(path.boundingRect().right(),middle)
            self.assertGreater(dots._hits[i*3][1]["pos"].x(),middle)
        self.assertEqual(len(dots._hits),6)
        self.assertEqual(v.item_at(dots._hits[-1][1]["pos"])["sampleIndex"],2)
        with self.assertRaises(ValueError):
            self.view(t.raincloud([dict(name="x", samples=[],box=[1,3,2,1,4])],names=("a","b","c")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
