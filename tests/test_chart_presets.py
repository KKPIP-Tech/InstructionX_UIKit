# -*- coding: utf-8 -*-
"""预设隔离、样式优先级、渐变与可换行图例。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainterPath
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Presets(unittest.TestCase):
    def setUp(self):
        self.v = ch.ChartWidget()
        self.addCleanup(self.v.close)

    def test_compatibility(self):
        opt = {"animation": False, "series": [{"type": "line", "data": [3, 4]}]}
        self.v.set_option(opt)
        self.assertTrue(self.v.series_renderers[0].opt.get("showSymbol", True))
        for preset, symbols in (("monitor", False), ("analysis", "auto"), ("report", "auto")):
            value = {**opt, "chartStyle": {"preset": preset}}
            self.v.set_option(value)
            self.assertEqual(value, self.v.option())
            self.assertEqual(self.v.series_renderers[0].opt["showSymbol"], symbols)
        self.v.set_option({**opt, "chartStyle": {"preset": "future"}})
        self.assertNotIn("lineStyle", self.v.series_renderers[0].opt)

    def test_overrides(self):
        self.v.resize(290, 600)
        opt = {"animation": False, "chartStyle": {"preset": "report"},
               "series": [{"type": "line", "name": "measured " * 2 + str(i), "data": [i, i + 1],
                           "showSymbol": False, "lineStyle": {"width": 0, "color": "tomato"}}
                          for i in range(8)]}
        self.v.set_option(opt)
        self.assertFalse(self.v.series_renderers[0].opt["showSymbol"])
        self.assertEqual(self.v.series_renderers[1].opt["lineStyle"]["width"], 0)
        self.assertEqual(self.v.legend._item_color("measured measured 0"), QColor("tomato"))
        entries = self.v.legend._item_rects
        self.assertGreater(len({r.y() for r in entries}), 1)
        for i, r in enumerate(entries):
            self.assertTrue(self.v.legend.rect.contains(r))
            self.assertTrue(all(not r.intersects(other) for other in entries[i+1:]))

    def test_canvas_gradient_offsets_and_ownership(self):
        from InstructionX_UIKit.charts.primitives import Ramp
        path = QPainterPath()
        path.addRect(1, 2, 40, 80)
        stops = tuple((step, QColor(10, 40, 100, alpha))
                      for step, alpha in ((0., 255), (.17, 173), (.65, 55), (1., 0)))
        style = Ramp(stops).brush(path, True)
        first = style.build()
        second = style.build()
        self.assertIsNot(first, second)
        self.assertEqual((style.start, style.end), (path.boundingRect().topLeft(),
                                                  path.boundingRect().bottomLeft()))
        for gradient in (first, second):
            self.assertEqual(len(gradient.stops()), len(stops))
            for actual, (position, color) in zip(gradient.stops(), stops):
                self.assertAlmostEqual(actual.position, position)
                self.assertEqual(actual.color, color)

    def test_gradient(self):
        opt = {"animation": False, "series": [
            {"type": "rangeArea", "data": [[0, 0, 5], [1, 3, 4]],
             "areaStyle": {"opacity": .4, "gradient": [[0, "gold"], [1, "teal"]]},
             "lineStyle": {"cap": "square", "join": "bevel"}}]}
        self.v.set_option(opt)
        self.v.setAttribute(Qt.WA_ShowWithoutActivating)
        self.v.show()
        APP.processEvents()
        self.assertFalse(self.v.grab().isNull())
        geom = self.v.series_renderers[0].geometry(1)
        self.assertGreater(len(geom.canvas().commands), 2)
        for key, value in (("opacity", 1.1), ("gradient", [[0, "gold"]]),
                           ("gradient", [[.6, "gold"], [.2, "teal"]])):
            with self.assertRaisesRegex(ValueError, "areaStyle"):
                self.v.update_series(0, {"areaStyle": {key: value}})
            self.assertEqual(self.v.option(), opt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
