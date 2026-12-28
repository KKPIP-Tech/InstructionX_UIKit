# -*- coding: utf-8 -*-
"""联动工作台的共同修订和断流重连"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts import templates as t
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Paired(unittest.TestCase):
    def test_revision(self):
        first=t.bode([[10.,2.,1.],[20.,4.,5.]],names=("甲","乙"))
        v=t.linked_charts(*first)
        self.addCleanup(v.close)
        self.assertTrue(v.top.set_cursor(12.))
        a=dict(start=0,end=1,rows=[dict(value=[10.,1.])])
        b=dict(start=0,end=1,rows=[dict(value=[9.,4.])])
        with self.assertRaises(ValueError):
            v.patch_data(a,b,base_revision=0,revision=2)
        self.assertEqual(v.top.data_status()["revisions"],{})
        b["rows"][0]["value"][0]=10.
        self.assertTrue(v.patch_data(a,b,base_revision=0,revision=2))
        self.assertFalse(v.patch_data(a,b,base_revision=0,revision=3))
        self.assertTrue(v.bottom.set_series_data(0,[[10.,4.],[20.,5.]],revision=3))
        self.assertFalse(v.patch_data(a,b,base_revision=2,revision=4))
        self.assertEqual(v.top.data_status()["revisions"],{0:2})
        v.reset_data_source()
        self.assertEqual(v.top._links.cursor,12.)
        self.assertTrue(v.set_data([[10.,3.]],[[10.,4.]],revision=0))
        self.assertEqual(v.bottom.data_status()["revisions"],{0:0})

    def test_section(self):
        data=dict(x=[0,1],y=[0,1],values=[[0.,2.],[4.,6.]])
        v=t.field_slice(data,path=[[0.,0.],[1.,1.]],step=.25)
        self.addCleanup(v.close)
        self.assertTrue(v.set_data(data,revision=9))
        v.set_path([[1.,1.],[0.,1.]])
        v.reset_data_source()
        self.assertTrue(v.set_data(data,revision=0))
        self.assertEqual(v.section()["values"].tolist(),[6.,5.5,5.,4.5,4.])
        self.assertEqual(v.section()["revision"],0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
