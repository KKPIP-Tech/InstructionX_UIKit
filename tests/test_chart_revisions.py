# -*- coding: utf-8 -*-
"""验证多列窗口、稳定键和多维数值修订。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.frames import append_window, owned, revise

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Revisions(unittest.TestCase):
    def test_rows(self):
        source = np.arange(12).reshape(4, 3)
        data = append_window(source, [[12, 13, 14]], 3)
        self.assertEqual(data.tolist(), [[6, 7, 8], [9, 10, 11], [12, 13, 14]])
        source.fill(0)
        self.assertFalse(data.flags.writeable)
        self.assertEqual(data[0, 0], 6)
        self.assertEqual(append_window([], [[1, 2], [2, 3]], 1), [[2, 3]])
        with self.assertRaises(ValueError):
            append_window(data, [[1, 2]], 4)
        updated = revise(data, {"start": 1, "end": 2, "rows": [[1, 2, 3]]})
        self.assertEqual(updated[1].tolist(), [1, 2, 3])
        self.assertEqual(data[1, 0], 9)
        with self.assertRaises(ValueError):
            revise(data, {"start": 1, "end": 2, "rows": [[1, 2]]})

    def test_objects(self):
        old = [{"id": "a", "value": 0}, {"id": "b", "value": 9}]
        new = revise(old, {"items": {"b": {"value": 12}}})
        self.assertEqual(new[1]["value"], 12)
        self.assertEqual(old[1]["value"], 9)
        for changes in ({"c": {}}, {"a": {"id": "b"}}):
            with self.assertRaises(ValueError):
                revise(old, {"items": changes})

    def test_volume(self):
        data = owned({"values": np.zeros((4, 5, 6)), "mask": np.ones((4, 5, 6), bool)})
        block = {"start": [1, 2, 3], "values": np.ones((2, 2, 2))}
        result = revise(data, {"blocks": [block]})
        self.assertEqual(result["values"].sum(), 8)
        self.assertFalse(result["values"].flags.writeable)
        self.assertIs(result["mask"], data["mask"])
        for start in ([2, 3, 4], [3, 2, 3], [-1, 1, 1], [0, 0]):
            with self.assertRaises(ValueError):
                revise(data, {"blocks": [block, dict(block, start=start)]})
        self.assertFalse(data["values"].any())


if __name__ == "__main__":
    unittest.main(verbosity=2)
