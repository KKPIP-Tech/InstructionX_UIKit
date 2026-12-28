# -*- coding: utf-8 -*-
"""热图缺测、缩放、重叠以及日历过滤后的数据归属。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Source(unittest.TestCase):
    def view(self, series, **axes):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(800,400)
        w.set_option(dict(animation=False,series=[dict(name="强度",type="heatmap",**series)],**axes))
        w._layout_all()
        return w

    def test_regular(self):
        data = [[0,0,None],[0,1,3],[1,1,4],[1,1,17],[3,0,7]]
        w = self.view(dict(data=data),xAxis=dict(type="category",data=list("ABCD")),
                      yAxis=dict(type="category",data=list("XY")))
        for zoom in (False,True):
            if zoom:
                w.set_view_range(1,2)
                w._layout_all()
            cells = w._series[0]._cells
            hit = w.item_at(cells[1]["rect"].center())
            self.assertEqual(hit["rawValue"],data[3])
            self.assertEqual((hit["dataIndex"],hit["sourceIndex"],hit["value"]),(3,3,17))
            if zoom:
                self.assertIsNone(w.item_at(cells[3]["rect"].center()))

    def test_calendar(self):
        data = [["2024-10-01",3],["2026-05-02",None],["2026-05-03",0]]
        w = self.view(dict(data=data, coordinateSystem="calendar"),calendar=dict(year=2026))
        cell, = w._series[0]._cells
        hit = w.item_at(cell["rect"].center())
        self.assertEqual((hit["dataIndex"],hit["sourceIndex"]),(2,2))
        self.assertEqual(hit["rawValue"],data[2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
