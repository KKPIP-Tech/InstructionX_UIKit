# -*- coding: utf-8 -*-
"""双向区间柱的分道、零跨度、跨窗端点与对象修订。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Bars(unittest.TestCase):
    def test_ranges(self):
        for horizontal in (False, True):
            with self.subTest(horizontal=horizontal):
                view = ch.ChartWidget()
                self.addCleanup(view.close)
                category = {"type": "category", "data": ["A", "B", "C"]}
                val = {"type": "value"}
                series = {"type": "rangeBar", "name": "x", "data": [
                    {"id": 5, "value": ["A", -5, 9]}, {"id": 6, "value": ["A", 4, 4]},
                    {"id": 7, "value": ["B", 8, 20]}]}
                view.set_option({"animation": False, "xAxis": val if horizontal else category,
                                 "yAxis": category if horizontal else val, "series": [
                                     series, {"type": "rangeBar", "name": "y", "data": [["A", -5, 11]]}]})
                a, b = view.series_renderers
                self.assertEqual(len(a._hits), 3)
                self.assertEqual(len(b._hits), 1)
                positions = []
                for _, info in a._hits + b._hits:
                    hit = view.item_at(info["pos"])
                    self.assertEqual(hit["id"], info["id"])
                    positions.append(hit["lane"])
                self.assertEqual(positions, [0, 1, 0, 2])
                self.assertEqual(a._hits[2][1]["duration"], 12)
                if horizontal:
                    self.assertTrue(view.set_view_range(0, 8))
                    view._layout_all()
                    self.assertEqual(a._hits[0][1]["value"], (-5., 9.))
                view.patch_series_data("x", {"items": {5: {"value": ["A", 0, 7]}}},
                                       base_revision=0, revision=1)
                view._layout_all()
                self.assertEqual(a._hits[0][1]["duration"], 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
