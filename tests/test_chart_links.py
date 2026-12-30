# -*- coding: utf-8 -*-
"""范围、数据游标和交互负载的公开契约。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.canvas_components import build_tooltip_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class LinkTest(unittest.TestCase):
    def make(self, **extra):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.set_option({"animation": False, "xAxis": {"type": "value"},
                      "series": [{"type": "line", "name": "a", "data": list(range(10))}], **extra})
        return v

    def test_feedback(self):
        a, b = self.make(), self.make(dataZoom=[{"type": "inside"}])
        records = []
        cursor = []
        marker = object()
        for view, other in ((a, b), (b, a)):
            view.view_range_changed.connect(records.append)
            view.view_range_changed.connect(lambda p, peer=other: peer.set_view_range(**{
                k: p[k] for k in ("start", "end", "origin")}))
            view.cursor_changed.connect(cursor.append)
            view.cursor_changed.connect(lambda p, peer=other: peer.set_cursor(**p))
        self.assertTrue(a.set_view_range(1, 7, origin=marker))
        self.assertTrue(a.set_view_range(1, 7))
        self.assertFalse(a.set_view_range(1, -1))
        self.assertFalse(a.set_view_range(100, 200))
        self.assertFalse(a.set_view_range(float("inf"), 1))
        self.assertEqual(len(records), 2)
        self.assertIs(records[1]["origin"], marker)
        self.assertEqual(b.primary_coord().x_axis.vmin, 1)
        self.assertTrue(a.set_cursor(2, origin=marker))
        self.assertTrue(b.set_cursor(2))
        self.assertEqual(len(cursor), 2)
        self.assertIs(cursor[1]["origin"], marker)
        self.assertIsNotNone(build_tooltip_scene(b))
        b.set_series_data(0, list(range(20)))
        b._layout_all()
        self.assertEqual(b.primary_coord().x_axis.vmax, 7)
        a.set_cursor(None)
        self.assertIsNone(build_tooltip_scene(b))
        self.assertEqual(len(cursor), 4)

    def test_single_band(self):
        v = self.make(xAxis={"type": "category", "data": list("ABCDEFGHIJ")})
        self.assertFalse(v.set_view_range(2.5, 3))
        self.assertTrue(v.set_view_range(4, 4))
        self.assertEqual(v.primary_coord().x_axis.categories, ["E"])
        self.assertTrue(v.set_view_range(-10, 3))
        self.assertEqual(v.primary_coord().x_axis.categories, list("ABCD"))
        self.assertTrue(v.set_view_range(7, 20))
        self.assertEqual(v.primary_coord().x_axis.categories, list("HIJ"))

    def test_click(self):
        v = self.make()
        points, cursors = [], []
        v.item_clicked.connect(points.append)
        v.cursor_changed.connect(cursors.append)
        v.set_series_data(0, [[0, 3], [1, 6], [2, 5]], revision=10)
        v._layout_all()
        pos = v.primary_coord().map_point(1, 6)
        v._links.track(v, pos)
        self.assertTrue(cursors)
        QTest.mouseClick(v, Qt.LeftButton, pos=pos.toPoint())
        self.assertEqual(len(points), 1)
        info = points[0]
        self.assertEqual((info["seriesIndex"], info["dataIndex"], info["revision"]), (0, 1, 10))
        info["rawValue"][0] = 91
        self.assertEqual(v.series_renderers[0].data()[1], [1, 6])

    def test_brush(self):
        v = self.make(brush={"type": "rect"})
        received, original = [], []
        v.selection_changed.connect(received.append)
        brush = next(x for x in v.components if x.option_key == "brush")
        brush.selected.connect(original.append)
        coord = v.primary_coord()
        brush.on_mouse_press(coord.map_point(2, 5))
        brush.on_mouse_release(coord.map_point(5, 2))
        self.assertTrue(original[0])
        self.assertEqual(len(received[0]["items"]), len(original[0]))
        self.assertEqual(received[0]["items"][0]["seriesIndex"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
