# -*- coding: utf-8 -*-
"""多系列实时输入、代次切换和旧窗口行为。"""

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


class Frames(unittest.TestCase):
    def setUp(self):
        self.v = ch.ChartWidget()
        self.addCleanup(self.v.close)
        self.v.set_option({"animation": False, "xAxis": {"type": "value"}, "yAxis": {},
                           "series": [{"name": "a", "type": "line", "data": [[0, 3]], "frameGroup": "g"},
                                      {"type": "skip-me"},
                                      {"name": "b", "type": "scatter", "data": [[0, 9]], "frameGroup": "g"}]})

    def test_group(self):
        v = self.v
        old = v.option()
        self.assertFalse(v.submit_frame({"a": [[1, 4]]}, sequence=1, timestamp_ns=1))
        self.assertEqual(v.data_status()["reason"], "incomplete-group")
        with self.assertRaises(TypeError):
            v.submit_frame({"a": [[1, 4]], "b": None}, sequence=1, timestamp_ns=1)
        self.assertEqual(v.option(), old)
        data = {"a": [[3, 5]], "b": [[3, 10]]}
        before = v.series_renderers
        self.assertTrue(v.submit_frame(data, sequence=3, timestamp_ns=2))
        data["a"][0][1] = 6
        self.assertEqual(v.option()["series"][0]["data"], [[3, 5]])
        self.assertEqual(before, v.series_renderers)
        self.assertFalse(v.submit_frame(data, sequence=3, timestamp_ns=3))
        self.assertFalse(v.submit_frame(data, sequence=4, timestamp_ns=1))
        self.assertEqual(v.data_status()["lastFrame"], (3, 2, (0, 2)))
        v.reset_data_source()
        self.assertTrue(v.submit_frame(data, sequence=1, timestamp_ns=0))

    def test_batch(self):
        v = self.v
        self.assertTrue(v.set_series_data(1, [[1, 2]], revision=4))
        self.assertFalse(v.set_series_data(1, [[1, 1]], revision=4))
        self.assertFalse(v.append_series_data(1, [[2, 7]], sequence=9))
        self.assertTrue(v.append_series_data(1, [[2, 7], [3, 8]], sequence=9, capacity=2))
        self.assertFalse(v.append_series_data("b", [[4, 9]], sequence=11, capacity=2))
        patch = {"start": 0, "end": 1, "rows": [[2, 8]]}
        self.assertFalse(v.patch_series_data("b", patch, base_revision=4, revision=6))
        self.assertTrue(v.patch_series_data("b", patch, base_revision=5, revision=6))
        self.assertEqual(v.data_status()["offsets"][2], 1)
        self.assertEqual(v.option()["series"][2]["data"], [[2, 8], [3, 8]])
        self.assertTrue(v.append_series_data("b", [[4, 9]], sequence=10, capacity=2))
        self.assertEqual(v.data_status()["offsets"][2], 2)
        v.update_option({"title": {"text": "传感器"}})
        self.assertEqual(v.data_status()["revisions"][2], 7)

    def test_disambiguation(self):
        self.v.set_option({"series": [{"name": "x"}, {"name": "x"}]})
        with self.assertRaises(ValueError):
            self.v.set_series_data("x", [9])
        self.assertTrue(self.v.set_series_data(1, [10]))
        self.assertTrue(self.v.set_stream_data([5], "x"))
        self.assertEqual([s["data"] for s in self.v.option()["series"]], [[5], [10]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
