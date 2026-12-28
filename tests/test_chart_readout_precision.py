# -*- coding: utf-8 -*-
"""检查微弱信号的精度、零值、百分比和显式精度优先级。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.readout import render
from demo.chart_lab.atlas.player import Player
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Precision(unittest.TestCase):
    def test_nonzero(self):
        for raw in (-.00043,.00043,3.e-20):
            self.assertAlmostEqual(float(render(raw,{}))/raw,1.)
            self.assertEqual(render(raw,{"precision":2}),"0.00")
        self.assertEqual(render(-.00043,{"percent":True,"precision":3}),"-0.043%")
        self.assertEqual(render(-0.,{"precision":1,"unit":"dB"}),"0.0 dB")

    def test_bode(self):
        p = Player("bode")
        self.addCleanup(p.widget.close)
        v = p.views[0]
        m = v.create_data_table(v,scope="raw").model()
        source = v.export_data("raw")["series"][0]["data"]
        for i in range(10):
            shown = m.index(i,3).data()
            self.assertTrue(shown.endswith(" dB"))
            self.assertAlmostEqual(float(shown[:-3]),source[i]["value"][1],places=12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
