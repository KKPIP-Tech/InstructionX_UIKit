# -*- coding: utf-8 -*-
"""砖形跳价、反转、原值和末砖修订。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.series_renko import renko_bricks
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def chart(self, kind, data, *, options=None, **style):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(dict(animation=False, series=[dict(type=kind, data=data, **style)], **(options or {})))
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_replay(self):
        result = renko_bricks([1, 1.3, 1.2, 1.05], size=.1, include_partial=True)
        self.assertEqual([b["close"] for b in result], [1.1, 1.2, 1.3, 1.1, 1.05])
        self.assertEqual([b["sourceIndex"] for b in result], [1,1,1,3,3])
        self.assertEqual(result[3]["open"], 1.2)
        self.assertFalse(result[-1]["complete"])
        with self.assertRaises(ValueError):
            renko_bricks([1, 1e7], max_bricks=10)
        with self.assertRaises(ValueError):
            self.chart("renko", result + result)

    def test_host_and_revise(self):
        data = [dict(open=1, close=2, price=2.2, time="a", sourceIndex=71)]
        r, = self.chart("renko", data).series_renderers
        info = r.chart.item_at(r._hits[0][1]["pos"])
        self.assertEqual((info["dataIndex"], info["sourceIndex"], info["rawValue"]), (0, 71, 2.2))
        v = self.chart("renko", [[1,10],[2,13],[3,11]], input="prices")
        self.assertEqual(len(v.series_renderers[0].bricks), 4)
        v.set_series_data(0, [[1,10],[2,11],[3,11]])
        v._layout_all()
        self.assertEqual(len(v.series_renderers[0].bricks), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
