# -*- coding: utf-8 -*-
"""核对 200 毫秒突发时钟和有序补发后的完整窗口。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from tests.perf.run_chart_burst import NS, BATCH, CAPACITY, source, schedule
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Burst(unittest.TestCase):
    def test_schedule(self):
        intervals = list(schedule())
        self.assertEqual(len(intervals),500)
        self.assertEqual(intervals[100],(NS,200))
        self.assertEqual(intervals[300],(2*NS,500))
        self.assertEqual(intervals[400],(2_200_000_000,100))
        self.assertTrue(all(0 < b[0]-a[0] == NS//a[1] for a,b in zip(intervals,intervals[1:])))

    def test_retransmit(self):
        values = source()
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.set_option(dict(animation=False,
                          series=[dict(name="波形",type="line",data=values[0,:CAPACITY])]))
        w.on_ui_activated()
        q = w.data_channel(0,mode="append",capacity=CAPACITY,first_sequence=1,max_batches=2)
        self.addCleanup(q.close)
        rejected = 0
        for n in range(1,501):
            pos = CAPACITY+(n-1)*BATCH
            data = values[0,pos:pos+BATCH]
            if not q.post(data,sequence=n):
                rejected += 1
                APP.processEvents()
                self.assertTrue(q.post(data,sequence=n))
        APP.processEvents()
        s = q.status()
        self.assertEqual((s["accepted"],s["dequeued"],s["retired_rows"]),(500,500,250000))
        self.assertEqual(s["rejected"],249)
        self.assertEqual(s["overBudget"],rejected)
        self.assertFalse(s["missing_ranges"])
        self.assertEqual(s["visible_sequence"],500)
        np.testing.assert_equal(w.export_data()["series"][0]["data"],values[0,-CAPACITY:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
