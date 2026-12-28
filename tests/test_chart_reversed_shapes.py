# -*- coding: utf-8 -*-
"""反向坐标中的区间、读数和命中。显式设置方向时数值始终按原始顺序返回。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Direction(unittest.TestCase):
    def view(self, cfg, *, horizontal=True, reverse=True, count=2, **settings):
        axis = dict(type="value", min=10 if reverse else 0, max=0 if reverse else 10)
        categories = dict(type="category", data=list(map(str, range(count))))
        w = ChartWidget()
        self.addCleanup(delete, w)
        w.resize(912, 618)
        w.set_option(dict(animation=False, xAxis=axis if horizontal else categories,
                          yAxis=categories if horizontal else axis, series=[cfg], **settings))
        w._layout_all()
        return w

    def test_status(self):
        data = [[0, 1, 4, "甲"], [0, 4, 7, "甲"], [0, 7, 9, "乙"],
                [1, -2, 1, "丙"], [1, 10, 12, "丁"], [1, 3., 3.001, "戊"]]
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                w = self.view(dict(type="statusTimeline", data=data), reverse=reverse)
                r, = w.series_renderers
                for row, sample, ident in ((0, 2, 0), (0, 6, 1), (0, 8, 2), (1, .3, 3)):
                    hit = w.item_at(r.point(row, sample))
                    self.assertEqual(hit["id"], ident)
                    self.assertEqual((hit["start"], hit["end"]), tuple(data[ident][1:3]))
                self.assertEqual(r.merged[0], [0, "甲", 1, 7])
                self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"], [0, 1, 2, 3, 5])
                shape, info = r._hits[-1]
                self.assertEqual(info["id"], 5)
                self.assertAlmostEqual(shape.boundingRect().width(), 1)
                self.assertEqual([i["id"] for i in r.selected_in(QRectF(r.point(0, 2), r.point(1, 6)))],
                                 [0, 1, 5])
                self.assertTrue(w.set_view_range(5, 8))
                w._layout_all()
                self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"], [1, 2])
                self.assertEqual(w.item_at(r.point(0, 6.5))["id"], 1)

    def test_gantt(self):
        data = [dict(id=1, start=2, end=6, progress=.25),
                dict(id=2, start=7, end=9, dependencies=[1]),
                dict(id=3, start=5, end=5, dependencies=[2])]
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                w = self.view(dict(type="gantt", data=data), count=3, reverse=reverse)
                r, = w.series_renderers
                c = w.primary_coord()
                x = lambda v: c.x_axis.map(v, c.plot.left(), c.plot.right())
                direction = -1 if reverse else 1
                routes = list(r.routes.values())
                self.assertEqual([len(row) for row in routes], [4, 6])
                for points in routes:
                    self.assertGreater(direction * (points[1].x() - points[0].x()), 0)
                    self.assertGreater(direction * (points[-1].x() - points[-2].x()), 0)
                items = r._geometry.items
                for arrow, start in ((items[1], 7), (items[3], 5)):
                    tip = arrow.path.elementAt(0).x
                    self.assertAlmostEqual(tip, x(start) - direction)
                    self.assertGreater(direction * (tip - arrow.path.elementAt(1).x), 0)
                first = r._hits[0][0].boundingRect()
                self.assertAlmostEqual(first.width(), abs(x(2) - x(6)))
                y = first.center().y()
                self.assertEqual(w.item_at(QPointF(x(4), y))["taskId"], 1)
                self.assertTrue(items[5].path.contains(QPointF(x(2.5), y)))
                self.assertFalse(items[5].path.contains(QPointF(x(5), y)))
                self.assertEqual(w.item_at(r._hits[-1][1]["pos"])["predecessors"], [2])
                self.assertTrue(w.set_view_range(4, 6))
                w._layout_all()
                self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"], [0, 2])

    def test_distribution(self):
        from InstructionX_UIKit.charts.cartesian_style import geometry
        for reverse in (False, True):
            for styled in (False, True):
                for kind, sample in (("candlestick", [2, 5, 1, 8]), ("boxplot", [1, 2, 4, 6, 8])):
                    with self.subTest(kind=kind, styled=styled, reverse=reverse):
                        cfg = dict(chartStyle=dict(preset="analysis")) if styled else {}
                        w = self.view(dict(type=kind, data=[sample]), count=1,
                                      horizontal=False, reverse=reverse, **cfg)
                        r, = w.series_renderers
                        c = w.primary_coord()
                        info = w.item_at(c.map_point(0, 4))
                        self.assertEqual(info["dataIndex"], 0)
                        self.assertEqual(info["value"], sample)
                        self.assertIsNone(w.item_at(c.map_point(0, 9)))
                        if kind == "boxplot" and styled:
                            for t in (.5, 1.):
                                shapes = geometry(r, t).items
                                box, = [s.path.boundingRect() for s in shapes if s.fill is not None]
                                self.assertAlmostEqual(box.height(), c.plot.height() * .4 * t)
                                self.assertAlmostEqual(box.center().y(), c.map_point(0, 4).y())

    def test_bars(self):
        from InstructionX_UIKit.charts.bar_groups import BarHits
        data = np.array([[i % 8, i % 3, i % 3 + 5] for i in range(80)])
        for reverse in (False, True):
            for horizontal in (False, True):
                with self.subTest(reverse=reverse, horizontal=horizontal):
                    w = self.view(dict(type="rangeBar", data=data), count=8,
                                  horizontal=horizontal, reverse=reverse)
                    r, = w.series_renderers
                    self.assertIsInstance(r._hits, BarHits)
                    self.assertEqual(len(r._hits), len(data))
                    groups = list(r._hits)
                    w.set_series_data(0, data.tolist())
                    w._layout_all()
                    self.assertEqual(len(r._hits), len(data))
                    for (a, info), (b, raw) in zip(groups, r._hits):
                        self.assertEqual(tuple(raw["value"]), tuple(info["value"]))
                        self.assertEqual(info["id"], w.item_at(info["pos"])["id"])
                        self.assertEqual(a.elementCount(), b.elementCount())
                        for i in range(a.elementCount()):
                            self.assertAlmostEqual(a.elementAt(i).x, b.elementAt(i).x)
                            self.assertAlmostEqual(a.elementAt(i).y, b.elementAt(i).y)


if __name__ == "__main__":
    unittest.main(verbosity=2)
