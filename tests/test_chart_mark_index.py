# -*- coding: utf-8 -*-
"""标点随源序列重算、缩放及来源追溯"""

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


class Mark(unittest.TestCase):
    def test_index(self):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(720,410)
        w.set_option(dict(chartStyle=dict(preset="analysis"),animation=False,
                   xAxis=dict(type="category",data=list("abcdef")),
                   series=[dict(type="line",name="选择",data=[None,1,2,8,8,9],
                                markPoint=dict(data=[dict(type="firstAtLeast",value=6),dict(dataIndex=1)]))]))
        marks=w.components[0]._marks
        self.assertEqual([m["dataIndex"] for m in marks],[3,1])
        self.assertEqual(w.item_at(marks[0]["box"].center())["rawValue"],8)
        self.assertTrue(w.set_series_data(0,[1,None,3,5,9,7],revision=3))
        w._layout_all()
        marks=w.components[0]._marks
        self.assertEqual(len(marks),1)
        hit=w.item_at(marks[0]["box"].center())
        self.assertEqual((hit["component"],hit["rawValue"],hit["dataIndex"],hit["revision"]),
                         ("markPoint",9,4,3))
        self.assertTrue(w.set_view_range(0,3))
        w._layout_all()
        self.assertFalse(w.components[0]._marks)

    def test_equal(self):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.set_option(dict(chartStyle=dict(preset="report"),animation=False,series=[
            dict(type="line",name="同名",data=[0,5,7]),
            dict(type="line",name="同名",data=[None,9,9],markPoint=dict(data=[dict(type="max")]))]))
        mark=w.components[0]._marks[0]
        hit=w.item_at(mark["box"].center())
        self.assertEqual((hit["rawValue"],hit["seriesIndex"],hit["sourceIndex"]),(9,1,1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
