# -*- coding: utf-8 -*-
"""分箱边界与密度守恒及滚动淘汰。"""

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


class Bins(unittest.TestCase):
    def test_explicit(self):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        bins = [[i - 4, i - 3, n] for i, n in enumerate([1, 2, 5, 12, 16, 8, 3, 1])]
        v.set_option({"animation": False, "series": [{"type": "histogram", "data": bins}]})
        r, = v.series_renderers
        self.assertEqual(sum(item["count"] for _, item in r._hits), 48)
        for x, row in [(-4, 0), (0, 4), (4, 7)]:
            self.assertEqual(r._nearest_value(None, x)["index"], row)
        for invalid in ([[0, 1, -1]], [[0, 1, 0], [.5, 1.5, 1]], [[0, 0, 1]],
                        [[0, 1, 1], [1, 3, 1]]):
            with self.assertRaises(ValueError):
                v.set_series_data(0, invalid)
        self.assertEqual(r.data(), bins)

    def test_samples(self):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.set_option({"animation": False, "series": [{"type": "histogram", "binMode": "samples",
                         "edges": [0, 1, 3], "density": True, "data": [0, 1, 2, 3]}]})
        r, = v.series_renderers
        self.assertEqual([b[2] for b in r._bins], [1, 3])
        self.assertAlmostEqual(sum((b-a)*h for a, b, _, h in r._bins), 1.)
        v.append_series_data(0, [.5, .7], sequence=1, capacity=4)
        v._layout_all()
        self.assertEqual([b[2] for b in r._bins], [2, 2])
        v.set_series_data(0, [])
        v._layout_all()
        self.assertFalse(r._hits)


if __name__ == "__main__":
    unittest.main(verbosity=2)
