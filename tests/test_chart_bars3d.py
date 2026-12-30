# -*- coding: utf-8 -*-
"""三维柱源 ID、有符号高度、固定气泡标尺。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three.geometry import build_object
from InstructionX_UIKit.charts.three import templates as t
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_bars(self):
        d = [dict(id="a", value=[1, 1, 0, 5]), dict(id="b", value=[2, 1, 4, 1]),
             dict(id="c", value=[3, 1, 0, 0]), dict(id="d", value=[4, 1, 1, None])]
        w = self.view(t.single("bar3D", d, zeroPlane=True, barWidth=(.7, .9)))
        bars, plane = w._objects[0].batches
        self.assertEqual(len(bars.ids), 26)
        self.assertEqual(set(bars.ids), {"a", "b", "c"})
        self.assertFalse(plane.meta["pickable"])
        result = w.item_at(w.project([1, 1, 5]))
        self.assertEqual(result["id"], "a")
        self.assertEqual(result["value"], [0, 5])
        self.assertFalse(result["interpolated"])
        self.assertTrue(w.patch_series_data(0, {"items": {"b": {"value": [2, 1, 4, 2]}}},
                                            base_revision=0, revision=1))
        self.assertEqual(w._objects[0].batches[0].values[12].tolist(), [4., 2.])
        self.assertFalse(w.export_image().isNull())

    def test_bubbles(self):
        w = self.view(t.bubble([["a", 0, 0, 0, 1], ["b", 1, 1, 1, 4]], area_range=(0, 16), sizes=(0, 40)))
        np.testing.assert_allclose(w._objects[0].batches[0].width, [10, 20])
        w.set_series_data(0, [dict(id="a", value=[0, 1, 2, 1])], revision=2)
        self.assertAlmostEqual(w._objects[0].batches[0].width[0], 10)
        with self.assertRaises(ValueError):
            w.set_series_data(0, [[1, 2, 3, -1]], revision=3)
        self.assertEqual(w.data_status()["revisions"][0], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
