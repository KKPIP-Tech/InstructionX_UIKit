# -*- coding: utf-8 -*-
"""剖线采样、局部修订、真实控件拖动和双图探针。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.field_data import Field
from InstructionX_UIKit.charts import templates as t
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Slice(unittest.TestCase):
    def setUp(self):
        a = np.arange(11, dtype=float)
        self.v = t.field_slice(dict(values=a[None, :]+2*a[:, None]), step=.5)
        self.addCleanup(self.v.close)
        self.v.resize(640, 460)
        self.v.show()
        APP.processEvents()

    def test_sample(self):
        v = self.v
        s = v.section()
        np.testing.assert_allclose(s["values"], s["distance"]+10)
        self.assertFalse(v.set_data({"values": [[1, 2], [1, 2]]}, revision=0))
        old = v._samples
        change = {"blocks": [{"start": [9, 4], "values": [[27]]}]}
        self.assertTrue(v.patch_data(change, base_revision=0, revision=1))
        self.assertIs(old, v._samples)
        change = {"blocks": [{"start": [5, 4], "values": [[29]]}]}
        self.assertTrue(v.patch_data(change, base_revision=1, revision=2))
        self.assertEqual(v.section()["values"][8], 29)
        v.set_path([[0, 0], [3, 4], [6, 0]], step=1)
        self.assertEqual(v.section()["distance"][-1], 10)
        got = []
        v.probe_changed.connect(got.append)
        v.profile_chart._layout_all()
        self.assertTrue(v.profile_chart.set_cursor(5))
        self.assertAlmostEqual(got[-1]["value"], 11)

    def test_drag(self):
        v = self.v
        chart = v.field_chart
        chart._layout_all()
        coord = chart.primary_coord()
        a, b = (coord.map_point(5, y).toPoint() for y in (5, 7))
        QTest.mousePress(chart, Qt.LeftButton, pos=a)
        QTest.mouseMove(chart, b)
        QTest.mouseRelease(chart, Qt.LeftButton, pos=b)
        self.assertTrue(np.allclose(v.section()["path"][:, 1], 7, atol=.15))
        self.assertFalse(chart.grab().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
