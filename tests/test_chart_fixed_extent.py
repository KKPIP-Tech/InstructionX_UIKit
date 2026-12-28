# -*- coding: utf-8 -*-
"""固定边界保留换数校验、缩放窗口和动态类别推断。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import T
import numpy as np
from unittest.mock import patch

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

    def test_fixed(self):
        w = self.view(dict(animation=False,xAxis=dict(min=0,max=8),yAxis=dict(min=-2,max=3),
                           series=[dict(name="s",type="hexbin",data=[[3.,1.]])]))
        r, = w.series_renderers
        c = w.primary_coord()
        before = [a.ticks() for a in (c.x_axis,c.y_axis)]
        w.set_view_range(1.,6.)
        with patch.object(type(r),"bounds",wraps=type(r).bounds) as scan:
            w.submit_frame({"s":[[1.,2.],[9.,1.]]},sequence=3,timestamp_ns=3)
            w._layout_all()
            scan.assert_not_called()
        self.assertEqual(r.count,1)
        self.assertEqual(c._full_x_range,(0,8))
        self.assertEqual((c.x_axis.vmin,c.x_axis.vmax),(1,6))
        self.assertEqual(c.y_axis.ticks(),before[1])
        with self.assertRaises(ValueError):
            w.set_series_data(0,[[0,0,-1]])
        self.assertEqual(r.count,1)

    def test_dynamic(self):
        w = self.view(dict(animation=False,xAxis=dict(min=0,max=10),yAxis=dict(type="category"),
                           series=[dict(name="s",type="statusTimeline",data=[[1,2,4,"a"]])]))
        w.submit_frame({"s":[[5,1,4,"b"]]},sequence=3,timestamp_ns=3)
        w._layout_all()
        self.assertEqual(w.primary_coord().y_axis._band_count(),6)
        self.assertEqual(w.item_at(w._series[0].point(5,2.))["state"],"b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
