# -*- coding: utf-8 -*-
"""状态段、事件去重与跨缩放框选。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_workspace import dispose
import numpy as np
from InstructionX_UIKit.charts.field_data import Field
from InstructionX_UIKit.charts import templates as t
from PySide6.QtCore import QPointF
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def chart(self, kind, data, *, options=None, **style):
        v = ch.ChartWidget()
        self.addCleanup(dispose, v)
        v.resize(840, 460)
        v.set_option(dict(animation=False, series=[dict(type=kind, data=data, **style)], **(options or {})))
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    opts = dict(yAxis=dict(type="category", data=["a", "b"]), xAxis=dict(type="value", min=0, max=10),
                brush={"toolbox": ["rect", "clear"]})

    def test_state(self):
        rows = [["a", 1, 3, "on"], ["a", 3, 4, "on"], ["b", 0, 10, "off"],
                ["a", 4, None, "unknown"]]
        v = self.chart("statusTimeline", rows, now=6, options=self.opts, hatchedStates=["unknown"])
        r, = v.series_renderers
        self.assertEqual(len(r.merged), 3)
        hit = v.item_at(r.point("a", 3.5))
        self.assertEqual((hit["duration"], hit["dataIndex"]), (1, 1))
        self.assertEqual(v.item_at(r.point("a", 4.5))["state"], "unknown")
        v.update_series(0, {"now": 8})
        self.assertEqual(v.item_at(r.point("a", 7))["duration"], 4)
        with self.assertRaises(ValueError):
            v.set_series_data(0, [["a", 6, 1, "on"]])

    def test_event(self):
        rows = [[0, 1, "A"], [0, 1, "B"], [0, 1, "B"], [1, 2, "A"]]
        v = self.chart("eventRaster", rows, options=self.opts)
        r, = v.series_renderers
        a = r.point(0, 1.)
        self.assertEqual(v.item_at(a)["count"], 2)
        c = next(c for c in v.components if getattr(c, "option_key", "") == "brush")
        result = []
        v.selection_changed.connect(result.append)
        c.on_mouse_press(a-QPointF(5, 5))
        c.on_mouse_release(a+QPointF(5, 5))
        self.assertEqual([i["id"] for i in result[0]["items"]], ["A", "B"])
        self.assertEqual(len(c._highlight_points()), 2)
        v.set_view_range(1.5, 3.)
        v._layout_all()
        self.assertEqual(len(r._hits), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
