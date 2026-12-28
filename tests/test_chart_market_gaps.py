# -*- coding: utf-8 -*-
"""全停牌时空档保留行身份，允许成交和停牌互换，错误修订整批拒绝。"""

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

    def test_repair(self):
        for n in (110,1024):
            pair = t.price_volume(list(map(str,range(n))),[None]*n,[None]*n,names=["p","v"])
            for opt,row,bad in zip(pair,([1.,2.,0.,4.],dict(value=3.,up=True)),
                                   ([1.,2.,3.],dict(value=-1.,up=True))):
                w = self.view(opt)
                r = w._series[0]
                self.assertEqual(w.option()["series"][0]["data"],[None]*n)
                for i in range(1,5):
                    self.assertTrue(w.patch_series_data(0,dict(start=101,end=102,rows=[row if i%2 else None]),
                                                      base_revision=i-1,revision=i))
                    w._layout_all()
                    self.assertEqual(len(r._quote_groups),i%2)
                    self.assertEqual(r.value_at_index(101) is None,i%2==0)
                with self.assertRaises(ValueError):
                    w.patch_series_data(0,dict(start=100,end=102,rows=[row,bad]),base_revision=4,revision=5)
                self.assertEqual(w.data_status()["revisions"],{0:4})
                self.assertEqual(w.option()["series"][0]["data"],[None]*n)
                self.assertTrue(w.append_series_data(0,[row],sequence=1,capacity=n))
                w._layout_all()
                self.assertIsNotNone(r.value_at_index(n-1))
                self.assertTrue(w.set_series_data(0,[None]*n))
                w._layout_all()
                self.assertFalse(r._quote_groups)
                w.update_series(0,dict(data=[None]*n))
                w._layout_all()
                self.assertFalse(w._series[0]._quote_groups)


if __name__ == "__main__":
    unittest.main(verbosity=2)
