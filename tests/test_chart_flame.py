# -*- coding: utf-8 -*-
"""火焰图父子守恒、空路径与排序。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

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

    def test_stacks(self):
        a = [[["main", "a"], 3], [["main", "a", "b"], 4], [["main", "b"], 5], [[], 2]]
        v = self.chart("flame", a, missingLabel="lost")
        r, = v.series_renderers
        self.assertEqual(sum(row["value"] for row in r.roots), 14)
        self.assertEqual(r.roots[0]["value"], 12)
        self.assertEqual(r.roots[0]["children"][0]["selfValue"], 3)
        self.assertTrue(v.drill_to(["main", "a"]))
        v.set_series_data(0, a[::-1])
        v._layout_all()
        self.assertEqual(r.current_path, ("main", "a"))
        row = next(info for _, info in r._hits if info.get("id") == "a")
        self.assertEqual(row["selfValue"], 3)
        self.assertEqual(row["value"], 7)
        with self.assertRaises(ValueError):
            v.set_series_data(0, [[["f"], -2]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
