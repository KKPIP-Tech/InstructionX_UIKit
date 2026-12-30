# -*- coding: utf-8 -*-
"""量价分箱的增量、停牌、恢复、漏绘及整图重建一致性。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from tests.perf.chart_price_input import Price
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

    def test_changes(self):
        src = Price()
        w = self.view(src.option())
        for i in (1,2,3):
            old = [r._quote_groups for r in (w._series[1],w._series[5])]
            self.assertTrue(src.send(w,i,i))
            w._layout_all()
            for j,r in enumerate((w._series[1],w._series[5])):
                if i>1:
                    self.assertIs(old[j][0],r._quote_groups[0])
                    self.assertIsNot(old[j][-1],r._quote_groups[-1])
        for seq,j in enumerate((8748,8747,16440,18000,4800,8748,8747),4):
            p = [None]*4 if seq in (4,5) else [119.,103.,76.,148.]
            v = None if seq in (4,5) else dict(value=7110,up=False)
            for k,row in ((1,p),(5,v)):
                self.assertTrue(w.patch_series_data(k,dict(start=j,end=j+1,rows=[row]),
                                                    base_revision=seq-1,revision=seq))
            if seq==6:
                continue
            w._layout_all()
            ref = self.view(w.option())
            for k in (1,5):
                r,target = w._series[k],ref._series[k]
                self.assertEqual(r._quote_groups,target._quote_groups)
                self.assertEqual(r._hits,target._hits)
                self.assertEqual(r.value_at_index(j),target.value_at_index(j))
            self.assertEqual(w.export_image(),ref.export_image())
            ref.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
