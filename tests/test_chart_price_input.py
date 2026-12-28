# -*- coding: utf-8 -*-
"""两万条交易数据的交替修订、三种周期和成组原子更新。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Market(unittest.TestCase):
    def test_volume_sum(self):
        from tests.perf.chart_flat_scene import chart_scene
        s = chart_scene("G01","both")
        w = s.window
        self.addCleanup(w.close)
        w.resize(1200,770)
        s.write(5,5)
        w._layout_all()
        c,v = s.source.levels(5)
        prices,volumes = w._series[1]._quote_groups,w._series[-1]._quote_groups
        self.assertEqual(sum(p["value"] for p in volumes),v[np.isfinite(c)].sum())
        for p,q in zip(prices,volumes,strict=True):
            self.assertEqual((p["index"],p["end"],p["cx"]),(q["index"],q["end"],q["cx"]))
            self.assertGreaterEqual(w.coords[-1].y_axis.vmax,q["value"])
            self.assertEqual(q["value"],v[q["index"]:q["end"]].sum())
            self.assertFalse(np.isnan(c[q["index"]:q["end"]]).any())

    def test_input(self):
        from tests.perf.chart_flat_scene import chart_scene
        s = chart_scene("G01","data16")
        self.addCleanup(s.window.close)
        w = s.window
        src = s.source
        for i in (1,6,20):
            s.write(i,i)
            self.assertEqual(w.data_status()["revisions"],{j:i for j in range(6)})
            close,amount = src.levels(i)
            price = w._series[1].data_view()
            self.assertEqual(len(price),20000)
            self.assertEqual(price[-1][1],close[-1])
            self.assertEqual(w._series[5].data_view()[-1]["value"],amount[-1])
            for slot,k in enumerate((5,20,60)):
                self.assertAlmostEqual(w._series[slot+2].data_view()[-1],np.nanmean(close[-k:]))
            for gap in src.settings["gaps"]:
                self.assertIsNone(price[gap])
                self.assertIsNone(w._series[5].data_view()[gap])
                self.assertTrue(np.isnan(w._series[0].data_view()[gap,1]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
