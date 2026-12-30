# -*- coding: utf-8 -*-
"""末条和缺测修订保留原始下标、只读快照与外部列表语义。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from unittest.mock import patch
import numpy as np
from InstructionX_UIKit.charts.data import NumericBuffer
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

    def test_compact(self):
        n = 20000
        src = np.arange(n,dtype=float)
        w = self.view(dict(animation=False,series=[dict(type="line",name="a",data=src)]))
        r = w.series_renderers[0]
        old = r.data_view()
        end = np.array([120.,45.])
        with patch.object(NumericBuffer,"to_list",side_effect=AssertionError("意外展开整列")):
            self.assertTrue(w.patch_series_data(0,dict(start=n-2,end=n,rows=end),base_revision=0,revision=1))
            mid = r.data_view()
            self.assertTrue(w.patch_frame({"a":dict(start=1,end=2,rows=[7.])},
                                         base_revision=1,revision=2,sequence=2,timestamp_ns=2))
        end[:] = 0.
        src[:] = 4.
        self.assertFalse(mid.raw.flags.writeable)
        self.assertFalse(r.data_view().raw.flags.writeable)
        self.assertFalse(np.shares_memory(old.raw,mid.raw))
        self.assertEqual(mid[-2:],[120.,45.])
        self.assertEqual(mid[1],1.)
        self.assertEqual(r.data_view()[1],7.)
        self.assertIs(type(w.option()["series"][0]["data"]),list)
        self.assertTrue(w.patch_series_data(0,dict(start=4,end=5,rows=[None]),base_revision=2,revision=3))
        self.assertTrue(np.isnan(r.data_view()[4]))
        for start,end,rows in [(1,3,[2.]),(n,n+1,[3.]),(1,2,[[7.,6.]])]:
            with self.assertRaises(ValueError):
                w.patch_series_data(0,dict(start=start,end=end,rows=rows),base_revision=3,revision=4)
        self.assertEqual(w.data_status()["revisions"],{0:3})


if __name__ == "__main__":
    unittest.main(verbosity=2)
