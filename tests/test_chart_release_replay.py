# -*- coding: utf-8 -*-
"""回放两个 Alpha 版本的图表宿主契约，期望从固定发布标签提取。"""

import ast
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QWidget
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)
BASE = json.loads((ROOT / "tests/fixtures/charts-3457853d.json").read_text("utf8"))


class ReleaseReplay(unittest.TestCase):
    def test_declarations(self):
        self.assertEqual(len(BASE["exports_1_0_4"]), 22)
        self.assertEqual(len(BASE["exports"]), 24)
        self.assertEqual(len(BASE["signatures"]), 113)
        self.assertEqual(len(BASE["signals"]), 1)
        for name in BASE["exports_1_0_4"] + BASE["exports"]:
            self.assertIn(name, ch.__all__)
            self.assertTrue(hasattr(ch, name))
        signatures = {}
        signals = {}
        for filename in ("core.py", "model.py", "stream.py"):
            module = ast.parse((Path(ch.__file__).parent / filename).read_text("utf-8-sig"))
            for top in module.body:
                cls = isinstance(top, ast.ClassDef)
                prefix = top.name + "." if cls else ""
                for obj in top.body if cls else [top]:
                    if isinstance(obj, ast.FunctionDef):
                        signatures[prefix + obj.name] = "(" + ast.unparse(obj.args) + ")" + (
                            " -> " + ast.unparse(obj.returns) if obj.returns else "")
                    if cls and isinstance(obj, ast.Assign) and isinstance(obj.value, ast.Call):
                        for target in obj.targets:
                            if isinstance(target, ast.Name):
                                signals[prefix + target.id] = ast.unparse(obj.value)
        for kind, actual in (("signatures", signatures), ("signals", signals)):
            for name, expected in BASE[kind].items():
                self.assertEqual(actual.get(name), expected, name)
        self.assertNotIn("InstructionX_UIKit.charts.three", sys.modules)

    def setUp(self):
        self.chart = ch.ChartWidget()
        self.assertIsInstance(self.chart, QWidget)
        self.chart.resize(720, 360)
        self.addCleanup(self.chart.deleteLater)
        self.addCleanup(self.chart.close)

    def test_release_104(self):
        chart = self.chart
        option = {"animation": False, "xAxis": {"type": "category", "data": ["甲", "乙"]},
                  "yAxis": {}, "series": [{"type": "bar", "name": k, "stack": "总量",
                                           "data": [4, 6]} for k in ("门店", "线上")]}
        self.assertIsNone(chart.set_option(option))
        option["series"][0]["data"][0] = 99
        self.assertEqual(chart.option()["series"][0]["data"][0], 4)
        self.assertTrue(chart.set_stream_data([7, 8], "门店"))
        self.assertEqual([s["data"] for s in chart.option()["series"]], [[7, 8], [4, 6]])
        chart.show()
        APP.processEvents()
        self.assertFalse(chart.grab().isNull())
        self.assertIsNone(chart.update_option({"xAxis": {"name": "月份"}, "series": [{"data": [1]}]}))
        self.assertEqual(chart.option()["xAxis"]["data"], ["甲", "乙"])
        self.assertEqual(len(chart.series_renderers), 1)
        self.assertIs(type(chart.series_renderers[0]), ch.SERIES_REGISTRY["line"])

    def test_release_105(self):
        chart = self.chart
        series = [{"name": "插件", "type": "unknown", "data": [0]},
                  {"name": "同名", "type": "line", "data": [1]},
                  {"name": "同名", "type": "line", "data": [2]}]
        model = ch.ChartOptionModel({"schema_version": 1, "animation": False, "series": series})
        chart.set_option_model(model)
        self.assertEqual(len(chart.series_renderers), 2)
        self.assertTrue(chart.set_stream_data([3], series="同名"))
        self.assertTrue(chart.set_stream_data([4], series=1))
        self.assertFalse(chart.set_stream_data([0], series=2))
        self.assertEqual([s["data"][0] for s in chart.option()["series"]], [0, 3, 4])
        self.assertEqual([s["data"][0] for s in model.option()["series"]], [0, 1, 2])
        chart.set_series_visible("同名", False)
        self.assertFalse(any(r.visible for r in chart.series_renderers))
        chart.set_option_model(None)
        snapshot = chart.option()
        for bad in (0, True, 1.0, 2):
            with self.assertRaises(ValueError):
                chart.set_option({"schema_version": bad})
            self.assertEqual(chart.option(), snapshot)

    def test_plugin_override(self):
        original = ch.SERIES_REGISTRY["line"]
        plugin = type(original.__name__, (ch.SeriesRenderer,), {})
        self.addCleanup(ch.register_series, "line", original)
        ch.register_series("line", plugin)
        self.chart.set_option({"animation": False, "series": [{"data": [7, 9]}]})
        self.assertIs(type(self.chart.series_renderers[0]), plugin)
        self.assertIsNot(type(self.chart.series_renderers[0]), original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
