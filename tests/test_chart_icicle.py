# -*- coding: utf-8 -*-
"""层级占比、面包屑、点击和缩放后原始容量。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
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

    def test_path(self):
        nodes = [dict(name="Root", id="r", children=[
            dict(name="A", value=5), dict(name="B", value=6, children=[dict(name="C", value=2)])])]
        v = self.chart("icicle", nodes)
        r, = v.series_renderers
        b = next(item for _, item in r._hits if item["id"] == "B")
        self.assertEqual(b["selfValue"], 4)
        self.assertAlmostEqual(b["share"], 6/11)
        QTest.mouseClick(v, Qt.LeftButton, pos=b["pos"].toPoint())
        self.assertEqual(r.current_path, ("r", "B"))
        self.assertFalse(v.drill_to(["missing"]))
        v.set_series_data(0, [dict(nodes[0], children=nodes[0]["children"][::-1])])
        v._layout_all()
        self.assertEqual(r.current_path, ("r", "B"))
        QTest.mouseClick(v, Qt.LeftButton, pos=r._hits[0][1]["pos"].toPoint())
        self.assertEqual(r.current_path, ())
        with self.assertRaises(ValueError):
            v.set_series_data(0, [dict(nodes[0], value=8)])
        self.assertTrue(v.drill_to(["r", "B"]))
        v.set_series_data(0, [dict(nodes[0], children=nodes[0]["children"][:1])])
        v._layout_all()
        self.assertEqual(r.current_path, ("r",))
        self.assertTrue(v.drill_to())
        v.update_series(0, {"orient": "vertical"})
        self.assertFalse(ready_image(v).isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
