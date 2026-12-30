# -*- coding: utf-8 -*-
"""独立验证重复呈现、丢帧、过期版本和时间边界。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.chart_display import metrics, gate
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ChartDisplay(unittest.TestCase):
    def test_edges(self):
        events, rows = self.events([(1, 20),(2, 119),(3, 130),(4, 200),(5, 390)])
        scores = metrics(events, rows, "a", "data", 110, 300)
        self.assertEqual(scores["display_interval_ns"]["maximum"], 190)
        self.assertEqual(scores["unique"], 3)
        self.assertTrue(scores["covered"])
        self.assertFalse(metrics(events[1:],rows,"a","data",110,300)["covered"])
        self.assertFalse(metrics(events[:-1],rows,"a","data",110,300)["covered"])
        self.assertEqual(scores["arrival_ns"]["p99"], 7)

    @staticmethod
    def events(pairs):
        return ([(stamp,i) for i,(_,stamp) in enumerate(pairs)],
                [dict(targets={"a":dict(data=version,submitted=stamp-1,sample=stamp-9,
                                        received=stamp-7,view=i+1,input=stamp-3)})
                 for i,(version,stamp) in enumerate(pairs)])

    def test_channels(self):
        events, rows = self.events([(1,20),(1,119),(2,130),(4,200),(3,220),(5,250),(6,300),(7,350)])
        del events[2]
        rows[5]["targets"]["b"] = rows[5]["targets"].pop("a")
        rows[6]["targets"]["a"]["stale"] = True
        scores = metrics(events,rows,"a","data",110,320)
        self.assertEqual((scores["unique"],scores["repeated"],scores["missed"]), (1,1,2))
        self.assertEqual((scores["qt_fresh"],scores["stale"],scores["reverse"]), (2,1,1))
        self.assertEqual(metrics(events,rows,"a","view",110,320)["unique"],3)
        self.assertTrue(gate(scores))

    def test_source_edges(self):
        events,rows = self.events([(1,40),(2,180),(3,210),(6,320),(7,370)])
        samples = [dict(data=i,sample=t,received=t+1,merged=i==4)
                   for i,t in enumerate([30,90,198,220,260,299,340],1)]
        scores = metrics(events,rows,"a","data",100,300,source=samples)
        self.assertEqual(scores["unique"], 2)
        self.assertEqual(scores["missed"], 0)
        audit = scores["source"]
        self.assertEqual((audit["produced"],audit["visible"],audit["first_after_stop"]),(4,2,1))
        self.assertEqual(audit["missing_ranges"], [[4,6]])
        self.assertEqual(audit["merged"],1)
        self.assertEqual(audit["arrival_ns"]["samples"],2)
        self.assertIn("低频样本缺失",gate(scores,high_rate=False))
        # 尾部可见的批次不能被漏掉，合并的批次不能再算一次显示。
        samples[-2]["merged"] = True
        audit = metrics(events,rows,"a","data",100,300,source=samples)["source"]
        self.assertEqual(audit["invalid"],1)
        self.assertEqual(audit["arrival_ns"]["samples"],1)

    def test_rate(self):
        events,rows = self.events([(t+1,10_000_000*(t+1)) for t in range(130)])
        self.assertFalse(gate(metrics(events,rows,"a","data",100_000_000,1_100_000_000)))
        events,rows = self.events([(t+1,100_000_000*(t+1)) for t in range(16)])
        report = metrics(events,rows,"a","data",200_000_000,1_200_000_000)
        self.assertFalse(gate(report,high_rate=False))
        self.assertTrue(gate(report))


if __name__ == "__main__":
    unittest.main(verbosity=2)
