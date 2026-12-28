# -*- coding: utf-8 -*-
"""核对图鉴的坐标系和成交量读数可见性。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas import analysis,special,classic,accessories
from InstructionX_UIKit.charts.primitives import Label
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Axes(unittest.TestCase):
    def test_requested(self):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        for build,coords in ((classic.pie,[]),(classic.graph,[]),(classic.gauge,[]),
                             (analysis.chord,[]),(special.flame,[]),(accessories.calendar,["calendar"]),
                             (accessories.singleAxis,["singleAxis"]),(accessories.polar,["polar"]),
                             (special.renko,["grid"]),(analysis.spectrogram,["grid"])):
            with self.subTest(build=build.__name__):
                w.set_option(build(1))
                self.assertEqual([c.kind for c in w._coords],coords)

    def test_full_price_labels(self):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(840,410)
        w.set_option(analysis.footprint(3))
        w._layout_all()
        g=w._series[0]._geometry
        labels=[item for item in g.items if isinstance(item,Label)]
        self.assertEqual(len(labels),63)
        for label in labels:
            self.assertIn("×",label.text)
            self.assertTrue(g.plot.contains(label.rect.center()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
