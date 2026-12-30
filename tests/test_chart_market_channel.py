# -*- coding: utf-8 -*-
"""异步通道跨越空档追加成交时保留位置和序号。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from InstructionX_UIKit.charts import templates as t
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_gaps(self):
        for n in (128,1024):
            pair = t.price_volume(list(map(str,range(n))),[None]*n,[None]*n,names=["p","v"])
            for opt,record in zip(pair,([1.,2.,.6,3.],dict(value=123,up=True))):
                w = self.view(opt)
                feed = w.data_channel(0,mode="append",capacity=n,first_sequence=8)
                w.on_ui_activated()
                self.assertTrue(feed.post([record],sequence=8))
                self.assertTrue(feed.post([None,record],sequence=9))
                APP.processEvents()
                self.assertFalse(feed.status()["resync"])
                self.assertEqual(w.option()["series"][0]["data"][-3:],[record,None,record])
                self.assertEqual(w.data_status()["sequences"],{0:9})
                feed.close()
                w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
