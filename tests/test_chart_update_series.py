# -*- coding: utf-8 -*-
"""共享模型只提交一次，视图本地流式数据和未改渲染器独立保留。"""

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


class LocalWindow(unittest.TestCase):
    def setUp(self):
        self.options = {"animation": False, "series": [
            {"type": "absent"},
            {"type": "line", "name": "A", "data": [1, 2], "lineStyle": {"width": 3}},
            {"type": "bar", "name": "A", "data": [2, 3]}]}
        self.model = ch.ChartOptionModel(self.options)
        self.views = [ch.ChartWidget(), ch.ChartWidget()]
        for i, widget in enumerate(self.views):
            self.addCleanup(widget.close)
            widget.set_option_model(self.model)
            widget.set_stream_data([i, 50 + i], "A")
            widget.set_series_data(1, [i + 8], revision=19)

    def test_independent(self):
        a, b = self.views
        events = []
        self.model.option_changed.connect(events.append)
        old = b.series_renderers[1]
        self.assertTrue(a.update_series("A", {"lineStyle": {"opacity": .4}}))
        self.assertEqual(len(events), 1)
        self.assertEqual(self.model.revision, 2)
        self.assertIs(b.series_renderers[1], old)
        self.assertEqual(self.model.option()["series"][1]["data"], [1, 2])
        for i, view in enumerate(self.views):
            line, bar = view.series_renderers
            self.assertEqual(line.opt["data"], [i, 50 + i])
            self.assertEqual(bar.opt["data"], [i + 8])
            self.assertEqual(line.opt["lineStyle"], {"width": 3, "opacity": .4})
            self.assertEqual(view.data_status()["revisions"], {2: 19})
        self.assertTrue(b.update_series(1, {"data": [4]}))
        self.assertEqual(len(events), 2)
        self.assertEqual(a.data_status()["revisions"], {})
        for i, view in enumerate(self.views):
            self.assertEqual(view.series_renderers[0].data(), [i, 50 + i])
            self.assertEqual(view.series_renderers[1].data(), [4])
        self.model.set_option(self.options)
        self.assertEqual(a.series_renderers[0].data(), [1, 2])

    def test_rejections(self):
        a, b = self.views
        original = b.option()
        self.assertFalse(a.update_series("X", {}))
        for patch in ({"name": "X"}, {"type": "scatter"}, {"coordinateSystem": "polar"}):
            with self.assertRaises(ValueError):
                a.update_series(0, patch)
        with self.assertRaises(TypeError):
            a.update_series(0, None)
        self.assertEqual(b.option(), original)
        self.assertEqual(self.model.revision, 1)
        a.set_option_model(None)
        self.assertTrue(a.update_series(1, {"data": [18]}))
        self.assertEqual(b.option(), original)

    def test_registry(self):
        a, b = self.views
        result = a.capabilities()
        self.assertFalse(result["canvasActive"])
        self.assertIn("rangeArea", result["directCanvas"])
        old = ch.SERIES_REGISTRY["line"]
        self.addCleanup(ch.register_series, "line", old)
        ch.register_series("line", type(old.__name__, (old,), {}))
        self.assertIn("line", a.capabilities()["series"])
        self.assertNotIn("line", a.capabilities()["directCanvas"])
        result.clear()
        self.assertIn("bar", b.capabilities()["directCanvas"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
