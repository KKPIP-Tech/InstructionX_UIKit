# -*- coding: utf-8 -*-
"""源数据换表和外观刷新有不同的状态生命周期。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.primitives import Label
from InstructionX_UIKit.charts.readout import value_text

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

    def test_restyle_export_replace(self):
        opt = dict(parallelAxis=[dict(min=0,max=10),dict(min=0,max=10)],
                   series=[dict(type="parallel",name="D",chartMode="axes",data=[[1,2],[3,4]])],
                   animation=False,chartStyle=dict(preset="analysis"))
        w = self.view(opt)
        w.set_parallel_axes(order=[1,0],filters={0:(0,2)})
        snapshot = w.parallel_axes()
        w.update_option(dict(chartStyle=dict(preset="report")))
        self.assertEqual(w.parallel_axes(),snapshot)
        w.update_series(0,dict(lineStyle=dict(width=2.)))
        self.assertEqual(w.parallel_axes(),snapshot)
        w.export_image(size=(360,258))
        self.assertEqual(w.parallel_axes(),snapshot)
        w.update_series(0,dict(axisFilters={1:(0,9)}))
        self.assertEqual(w.parallel_axes()["sourceIndices"],[0,1])
        self.assertEqual(w.parallel_axes()["order"],(1,0))
        w.update_option(dict(series=opt["series"]))
        self.assertEqual(w.parallel_axes()["filters"],{})
        self.assertEqual(w.parallel_axes()["order"],(0,1))

    def test_active_reset_by_option(self):
        source = dict(series=[dict(type="pie",chartMode="sectors",data=[1,2,3])],animation=False)
        w = self.view(source)
        r = w.series_renderers[0]
        r.activate_item(r._hits[1][1])
        w.update_option(dict(chartStyle=dict(preset="monitor")))
        self.assertEqual(w.series_renderers[0].active,1)
        w.set_option(source)
        self.assertIsNone(w.series_renderers[0].active)


if __name__ == "__main__":
    unittest.main(verbosity=2)
