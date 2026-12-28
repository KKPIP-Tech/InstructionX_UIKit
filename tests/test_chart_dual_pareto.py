# -*- coding: utf-8 -*-
"""同轴帕累托示例、源顺序、阈值、回放与空分母。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.player import Player
from InstructionX_UIKit.charts import templates as t
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Pareto(unittest.TestCase):
    def test_compatible(self):
        data=[("a",20),("b",50),("c",20),("d",10)]
        bar,line=t.pareto(data,names=("n","p"))
        opt=t.pareto(data,names=("n","p"),dual_axis=True)
        self.assertEqual(bar["series"][0]["data"],opt["series"][0]["data"])
        self.assertEqual(line["series"][0]["data"],opt["series"][1]["data"])
        self.assertEqual(opt["series"][1]["sourceIndices"],[1,0,2,3])
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(750,460)
        w.set_option(opt)
        marks=next(c for c in w.components if c.option_key=="markPoint")
        self.assertEqual(marks._marks[0]["pos"],w.coords[1].map_point(2,90.))
        w.submit_frame({"n":[100,10,5,5],"p":[83.33,91.67,95.83,100.]},sequence=1,timestamp_ns=10)
        w._layout_all()
        self.assertEqual(marks._marks[0]["pos"],w.coords[1].map_point(0,83.33))
        w.set_option(t.pareto([("a",0)],names=("n","p"),dual_axis=True))
        self.assertEqual(w._series[1].data(),[None])
        self.assertFalse(next(c for c in w.components if c.option_key=="markPoint")._marks)

    def test_demo(self):
        p=Player("pareto")
        self.addCleanup(p.widget.close)
        self.assertEqual(len(p.views),1)
        self.assertEqual(len(p.widget.coords),2)
        self.assertTrue(p.advance(local=True))
        self.assertTrue(p.advance())
        self.assertEqual(p.widget.data_status()["revisions"],{0:2,1:2})


if __name__ == "__main__":
    unittest.main(verbosity=2)
