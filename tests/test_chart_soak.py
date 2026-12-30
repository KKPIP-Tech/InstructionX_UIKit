# -*- coding: utf-8 -*-
"""核对资源趋势计算与切页后提交次序。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.run_chart_soak import statistics, NS, Laboratory
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Lifecycle(unittest.TestCase):
    def test_slope(self):
        data = [dict(at_ns=t*NS, handles=100+t//3,working_set=99-t) for t in (0,3,6,9)]
        report = statistics(data,NS)
        self.assertEqual(report["working_set"]["peak"],96)
        self.assertEqual(report["handles"]["count"],3)
        self.assertAlmostEqual(report["handles"]["per_minute"],20)
        self.assertAlmostEqual(report["working_set"]["per_minute"],-60)
        self.assertEqual(statistics(data,10*NS),{})
        self.assertNotIn("private_bytes",report)

    def test_replay(self):
        lab = Laboratory("both")
        self.addCleanup(lab.window.close)
        self.addCleanup(setattr,lab.timer,"scene",None)
        lab.update(1,1,1)
        lab.set_paused(True)
        lab.update(2,2,2)
        for chart in lab.targets.values():
            self.assertEqual(chart.data_status()["lastFrame"][0],1)
        lab.set_paused(False)
        lab.update(3,3,3)
        self.assertEqual(lab.counter,2)
        for chart in lab.targets.values():
            self.assertEqual(chart.data_status()["lastFrame"][0],2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
