# -*- coding: utf-8 -*-
"""核对稀疏泳道、未结束区间、标签和输入拒绝。"""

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
from InstructionX_UIKit.charts.series_events import StatusTimeline, EventRaster

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Rows(unittest.TestCase):
    def test_extent(self):
        o = dict(data=[[np.int64(7),12,17,"活动"],["甲",10,21,"结束"],["甲",20,None,"结束"]],now=26)
        self.assertEqual(StatusTimeline.extent_and_count(o),([[0,10],[8,26]],8))
        self.assertEqual(StatusTimeline.extent_and_count({}),([],0))
        self.assertEqual(EventRaster.extent_and_count(dict(data=[["甲",11,"A"],["甲",8,"A"],
                                                               ["乙",13,"A"]])),([[0,11],[2,13]],2))

    def test_errors(self):
        for r in ([np.int32(-1),1,2,"a"],[1,5,4,"b"],["甲",3,None,"a"],[1,2,np.nan,"b"]):
            with self.assertRaises(ValueError):
                StatusTimeline.validate(dict(data=[r]),{})
        with self.assertRaises(ValueError):
            StatusTimeline.validate(dict(data=[[0,1,2,"a"],dict(value=[0,2,4,"b"],id=0)]),{})


if __name__ == "__main__":
    unittest.main(verbosity=2)
