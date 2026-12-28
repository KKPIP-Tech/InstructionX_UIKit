# -*- coding: utf-8 -*-
"""状态显示合并与原始记录的点选、遮挡和选框顺序。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_workspace import dispose
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import T
import numpy as np
from InstructionX_UIKit.charts.series_events import StatusTimeline, EventRaster
from PySide6.QtCore import QRectF

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(dispose, w)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_intervals(self):
        rows = [[1,5,9,"a"],[0,1,3,"a"],[0,3,7,"a"],[1,6,7,"b"],
                [0,10,17,"c"],[0,-10,-2,"a"],[0,-1,1,"a"]]
        w = self.view(dict(animation=False,xAxis=dict(min=0,max=10),yAxis=dict(type="category",data=["甲","乙"]),
                           series=[dict(type="statusTimeline",data=rows)]))
        r = w.series_renderers[0]
        self.assertEqual(r.merged,[[0,"a",-10,-2],[0,"a",-1,7],[0,"c",10,17],[1,"a",5,9],[1,"b",6,7]])
        self.assertEqual([i["id"] for _,i in r._hits],[0,1,2,3,6])
        for row,time,expected in ((0,2,1),(0,3.5,2),(1,6.5,3),(1,8.5,0),(0,.5,6)):
            hit = w.item_at(r.point(row,time))
            self.assertEqual(hit["id"],expected)
            self.assertEqual(hit["start"],rows[expected][1])
        a,b = r.point(0,2),r.point(1,6.5)
        box = QRectF(a,b)
        result = r.selected_in(box)
        self.assertEqual([z["dataIndex"] for z in result],[0,1,2,3])
        self.assertEqual([z["duration"] for z in result],[4,2,4,1])
        r.selected_in(QRectF(a,a))
        w.set_series_data(0,[])
        w._layout_all()
        self.assertEqual(r.selected_in(box),[])
        self.assertIsNone(r.hit_test(a))


if __name__ == "__main__":
    unittest.main(verbosity=2)
