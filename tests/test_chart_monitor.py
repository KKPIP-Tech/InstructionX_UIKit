# -*- coding: utf-8 -*-
"""监控工作台同帧换数、暂停回看与恢复。"""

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
from demo.chart_lab.monitor import Monitor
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

    def test_monitor(self):
        w = self.create(Monitor)
        self.assertTrue(w.clock.isActive())
        w.set_paused(True)
        w.advance()
        self.assertEqual(w.hist.data_status()["lastFrame"][0], w.timeline.data_status()["lastFrame"][0])
        r, = w.hist.series_renderers
        w.hist._layout_all()
        hit = next(info for _, info in r._hits if info["value"] > 2)
        w.locate(hit)
        self.assertFalse(w.following)
        self.assertIn("首次", w.status.text())
        w.resume()
        self.assertTrue(w.following)
        self.assertTrue(w.clock.isActive())
        w.hide()
        self.assertFalse(w.clock.isActive())
        w.set_paused(True)
        w.show()
        self.assertFalse(w.clock.isActive())


if __name__ == "__main__":
    unittest.main(verbosity=2)
