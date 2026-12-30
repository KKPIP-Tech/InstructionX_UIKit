# -*- coding: utf-8 -*-
"""按交线端点计数鞍点、遮罩和无交线大网格，超限保留原图。"""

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
from InstructionX_UIKit.charts import core
from InstructionX_UIKit.charts.series_flow import integrate_flow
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

    def test_contour(self):
        a = np.zeros((8,8),float)
        alt = np.indices(a.shape).sum(axis=0)%2
        w = self.view(dict(animation=False,series=[dict(type="contour",levels=[.5],data=a)]))
        with patch.object(core, "_MAX_GEOMETRY_POINTS", 195):
            self.assertTrue(w.set_series_data(0,a,revision=1))
            with self.assertRaisesRegex(ValueError,"几何预算"):
                w.set_series_data(0,alt,revision=2)
            self.assertEqual(w.data_status()["revisions"], {0:1})
            np.testing.assert_equal(w.option()["series"][0]["data"],a)
            self.assertTrue(w.set_series_data(0,dict(values=alt,mask=alt),revision=2))
        with patch.object(core, "_MAX_GEOMETRY_POINTS", 196):
            self.assertTrue(w.set_series_data(0,alt,revision=3))

    def test_flow(self):
        field = dict(values=np.ones((5,6,2)))
        seeds = [[0.,0.],[0.,1.]]
        with patch.object(core,"_MAX_GEOMETRY_POINTS",5):
            with self.assertRaisesRegex(ValueError,"几何预算"):
                integrate_flow(field, seeds, step=.2, max_steps=2)
            self.assertEqual(len(integrate_flow(field,seeds,step=.2,max_steps=1)),2)
            with self.assertRaisesRegex(ValueError,"几何预算"):
                self.view(dict(series=[dict(type="vectorField",name="V",data=field),
                     dict(type="streamline",fieldRef="V",seeds=seeds,maxSteps=2)]))
            with self.assertRaisesRegex(ValueError,"几何预算"):
                self.view(dict(series=[dict(type="streamline",data=[np.ones((3,2))]*2)]))

    def test_mesh(self):
        data = dict(V=[[0,0],[1,0],[1,1],[0,1]],F=[[0,1,2],[0,2,3]],values=[1,2,3,4])
        with patch.object(core,"_MAX_GEOMETRY_POINTS",5):
            with self.assertRaisesRegex(ValueError,"几何预算"):
                self.view(dict(series=[dict(type="meshField",data=data)]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
