# -*- coding: utf-8 -*-
"""核算每一批在乱序、补包超时、覆盖、关闭时的最终归属。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.inbox import Inbox
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Totals(unittest.TestCase):
    def check_totals(self,q):
        s=q.status()
        self.assertEqual(s.get("accepted",0), sum(s.get(k,0) for k in
            ("pending","merged","dequeued","discarded")))

    def test_reorder(self):
        now=[0]
        released = []
        q=Inbox(mode="append",first_sequence=101,clock=lambda:now[0],max_gap_ms=3)
        for i in (105,102,108,101,109,107):
            self.assertTrue(q.post([i],sequence=i,release=released.append))
        self.assertFalse(q.post([101],sequence=101))
        self.check_totals(q)
        now[0]+=4_000_000
        ready=q.drain()
        self.assertEqual(q.status()["missing_ranges"],((103,105),(106,107)))
        self.assertEqual(q.status()["missing"],3)
        self.assertEqual(q.status()["discarded"],4)
        self.assertEqual(q.status()["dequeued"],2)
        self.check_totals(q)
        q.release(ready)
        self.assertEqual(sorted(released),[101,102,105,107,108,109])
        q.reset(first_sequence=1)
        self.assertEqual(q.status()["missing_ranges"],())
        q.post([1],sequence=1)
        q.block()
        self.check_totals(q)
        self.assertEqual(q.status()["discarded"],5)

    def test_latest(self):
        q=Inbox()
        for i in range(50):
            q.post([i],sequence=i)
            self.check_totals(q)
        self.assertEqual(q.status()["merged"],49)
        self.assertEqual(q.status()["discarded"],0)
        q.reset(close=True)
        self.assertEqual(q.status()["discarded"],1)
        self.check_totals(q)


if __name__ == "__main__":
    unittest.main(verbosity=2)
