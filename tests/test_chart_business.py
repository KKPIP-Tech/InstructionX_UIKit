# -*- coding: utf-8 -*-
"""经营工作台余额和跨窗工期，量价工作台停牌回查与同步缩放。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from demo.chart_lab.business import Business
from demo.chart_lab.finance import Finance, combine
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Workbench(unittest.TestCase):
    def create(self, cls):
        w = cls()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(w.close)
        w.resize(1160, 660)
        w.show()
        APP.processEvents()
        return w

    def test_business(self):
        w = self.create(Business)
        w.narrow()
        w.budget._layout_all()
        w.tasks._layout_all()
        self.assertAlmostEqual(w.budget.series_renderers[0]._values[-1]["after"], 70)
        a, b = w.tasks.series_renderers
        hit = next(info for _, info in a._hits if info["id"] == "P1")
        self.assertEqual(hit["duration"], 9)
        w.choose(w.tasks.item_at(hit["pos"]))
        self.assertIn("P1", w.status.text())
        w.resume()
        self.assertEqual(w.tasks._links.bounds, (0, 32))

    def test_finance(self):
        w = self.create(Finance)
        w.set_paused(True)
        w.advance()
        w.price.set_cursor(17)
        self.assertIn("停牌", w.status.text())
        self.assertEqual(w.volume._links.cursor, 17)
        self.assertEqual(combine(w.bars, w.amount, 17, 19), (None, None))
        w.zoom_recent()
        self.assertEqual(w.volume._links.bounds, (64, 95))
        a, b = combine(w.bars, w.amount, 64, 96)
        self.assertEqual(b, sum(w.amount[64:]))
        self.assertEqual(a[:2], [w.bars[64][0], w.bars[-1][1]])
        w.resume()
        self.assertEqual(w.price._links.bounds, (0, 95))
        self.assertFalse(w.price.grab().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
