# -*- coding: utf-8 -*-
"""有向重复边、双向读数和自环独立端口。"""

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

    def test_flows(self):
        links = [dict(source=a, target=b, value=w) for a, b, w in [
            ("a", "b", 6), ("a", "b", 2), ("b", "a", 3), ("a", "a", 1)]]
        data = dict(nodes=["a", "b", "c"], links=links)
        v = self.chart("chord", data)
        r, = v.series_renderers
        self.assertEqual(r.flows["a", "b"], (8, [0, 1]))
        self.assertEqual((r.incoming["a"], r.outgoing["a"]), (4, 9))
        self.assertEqual(len(r._hits), 6)
        a = next(row["pos"] for shape, row in r._hits if row.get("node") == "a")
        v._hover_extensions(a)
        self.assertEqual(r._hover, "a")
        self.assertEqual(v.item_at(a)["outgoing"], 9)
        v._hover_extensions(None)
        self.assertIsNone(r._hover)
        v.set_series_data(0, dict(data, links=links[1:]))
        v._layout_all()
        self.assertEqual(r.outgoing["a"], 3)
        with self.assertRaises(ValueError):
            v.set_series_data(0, dict(data, nodes=["a"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
