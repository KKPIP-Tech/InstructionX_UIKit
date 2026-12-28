# -*- coding: utf-8 -*-
"""统计配对、缺测、参考线、尾部和注册覆盖。"""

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
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def view(self, option):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(option)
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_qq(self):
        o = t.qq_plot([[0,-1],[1,1],[2,4]], tails=(.2,.8))
        v = self.view(o)
        ref, dots = v.series_renderers
        self.assertEqual(dots.opt["type"], "scatter")
        self.assertEqual([it["symbol"] for it in dots.opt["data"]], ["diamond","circle","diamond"])
        info = v.item_at(dots._hits[2][1]["pos"])
        self.assertAlmostEqual(info["probability"],5/6)
        self.assertEqual(info["difference"], 2)
        with self.assertRaises(ValueError):
            t.qq_plot([[1,3],[2,1]])

    def test_difference(self):
        opt = t.bland_altman([[3,1],[4,None],[3,2],[6,2]], center=1, limits=[-1,2])
        self.assertEqual(opt["missingPairs"], [1])
        v = self.view(opt)
        r, = v.series_renderers
        hit = v.item_at(r._hits[-1][1]["pos"])
        self.assertEqual(hit["sourceIndex"],3)
        self.assertTrue(hit["outlier"])
        self.assertEqual(hit["rawValue"],[6,2])

    def test_plugin(self):
        from InstructionX_UIKit.charts.core import SERIES_REGISTRY
        old = SERIES_REGISTRY["scatter"]
        class Custom(old):
            pass
        self.addCleanup(ch.register_series,"scatter",old)
        ch.register_series("scatter",Custom)
        v = self.view(t.qq_plot([[0,0],[1,1]]))
        self.assertIs(type(v.series_renderers[-1]),Custom)


if __name__ == "__main__":
    unittest.main(verbosity=2)
