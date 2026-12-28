# -*- coding: utf-8 -*-
"""互斥组合、包含统计和面积守恒。"""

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
    def chart(self, kind, data, *, options=None, **style):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(dict(animation=False, series=[dict(type=kind, data=data, **style)], **(options or {})))
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_upset(self):
        members = [dict(sets=["a", "b"], id=1), dict(sets=["b"], id=2),
                   dict(sets=["a"], id=1), dict(sets=["b", "a"], value=3)]
        v = self.chart("upset", members, combinations=[["a"], ["b"], ["a", "b"], []], sort="input")
        r, = v.series_renderers
        self.assertEqual(r.totals, [4, 4])
        self.assertEqual([g[1] for g in r.groups], [1, 1, 3, 0])
        self.assertEqual(r._hits[0][1]["excluded"], ["b"])
        s, = self.chart("upset", members, mode="inclusive", combinations=[["b"]]).series_renderers
        self.assertEqual(s.groups[0][1], 4)
        self.assertCountEqual(s.groups[0][2], [1, 3])

    def test_area(self):
        r, = self.chart("marimekko", [["Z","b",0], ["x","b",5], ["x","a",10],
                                       ["y","b",2], ["y","b",3]]).series_renderers
        self.assertEqual(r.totals, {"Z":0, "x":15, "y":5})
        boxes = [path.boundingRect() for path, _ in r._hits]
        areas = [b.width()*b.height() for b in boxes]
        self.assertEqual(len(areas), 3)
        for a, (_, info) in zip(areas, r._hits):
            self.assertAlmostEqual(a/sum(areas), info["share"])
        self.assertEqual(r._hits[-1][1]["sourceIndices"], [3,4])
        with self.assertRaises(ValueError):
            self.chart("marimekko", [[0, "x", -1]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
