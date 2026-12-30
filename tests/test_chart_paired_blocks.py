# -*- coding: utf-8 -*-
"""配对视图中缺块的拒收、补交与剖面换源。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts import templates as t
import numpy as np
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Joined(unittest.TestCase):
    def test_slice(self):
        data = dict(values=np.arange(16.).reshape(4,4))
        v = t.field_slice(data,path=[[0.,1.],[3.,1.]],step=1.)
        self.addCleanup(v.close)
        self.assertTrue(v.set_data(data,revision=10))
        stable = v.section()
        chunks = [dict(start=[1,i],values=[[100.+i]]) for i in [1,2]]
        patch = dict(blockLayout=[dict(start=row["start"],shape=[1,1]) for row in chunks],
                     blocks=chunks[:1])
        self.assertFalse(v.patch_data(patch,base_revision=10,revision=11))
        self.assertEqual(v.field_chart.data_status()["reason"],"incomplete-blocks")
        np.testing.assert_equal(stable,v.section())
        patch["blocks"] = chunks[::-1]
        self.assertTrue(v.patch_data(patch,base_revision=10,revision=11))
        snap = v.section()
        self.assertEqual(list(snap["values"]),[4.,101.,102.,7.])
        self.assertEqual(snap["revision"],11)
        v.reset_data_source()
        self.assertFalse(v.patch_data(patch,base_revision=0,revision=1))
        self.assertEqual(v.field_chart.data_status()["reason"],"snapshot-required")
        np.testing.assert_equal(snap,v.section())
        v.reset_data_source()
        np.testing.assert_equal(snap,v.section())
        self.assertTrue(v.set_data(data,revision=0))
        result = v.section()
        self.assertEqual(result["sourceGeneration"],snap["sourceGeneration"]+2)
        self.assertEqual(result["revision"],0)
        self.assertEqual(list(result["values"]),[4.,5.,6.,7.])

    def test_paired(self):
        opt = dict(animation=False,xAxis=dict(type="value"),
                   series=[dict(type="line",data=[[0.,1.],[1.,2.]])])
        v=t.linked_charts(opt,opt)
        self.addCleanup(v.close)
        patch = dict(blockLayout=[dict(start=[1,1],shape=[1,1])],
                     blocks=[dict(start=[1,1],values=[[5.]])])
        for upper in (False,True):
            invalid = dict(patch,blocks=[])
            a,b = (invalid,patch) if upper else (patch,invalid)
            self.assertFalse(v.patch_data(a,b,base_revision=0,revision=1))
            failed = v.top if upper else v.bottom
            self.assertEqual(failed.data_status()["reason"],"incomplete-blocks")
            for chart in (v.top,v.bottom):
                self.assertEqual(chart.data_status()["revisions"],{})
        self.assertTrue(v.patch_data(patch,patch,base_revision=0,revision=1))
        for chart in (v.top,v.bottom):
            np.testing.assert_equal(chart.option()["series"][0]["data"],[[0.,1.],[1.,5.]])
            self.assertEqual(chart.data_status()["revisions"],{0:1})


if __name__ == "__main__":
    unittest.main(verbosity=2)
