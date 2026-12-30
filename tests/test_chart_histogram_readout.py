# -*- coding: utf-8 -*-
"""核验坐标提示、滚动样本来源、窄箱和反向缺测。"""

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


    def test_axis_exact_edges(self):
        for lo, hi in [(-.08, .42), (.42, -.08), (0, 55), (55, 0)]:
            cuts = np.linspace(min(lo,hi),max(lo,hi),56)
            rows = np.column_stack((cuts[:-1],cuts[1:],np.arange(1,56)))
            w = self.view(dict(animation=False, xAxis=dict(type="value",min=lo,max=hi),
                tooltip=dict(trigger="axis"), series=[dict(type="histogram",data=rows)]))
            r, = w.series_renderers
            for i, edge in enumerate(cuts):
                pos = r._coord.map_point(edge,.5)
                w._resolve_tooltip(pos)
                text = w.tooltip._lines[-1][-1]
                self.assertTrue(text.endswith(("]" if i>=54 else ")")+"  "+str(min(i+1,55))), (text,i))
                self.assertEqual(w.item_at(pos)["rawValue"].tolist(),rows[min(i,54)].tolist())

    def test_sample_indices(self):
        w = self.view(dict(animation=False, tooltip=dict(trigger="item"),
            series=[dict(type="histogram",binMode="samples",edges=[0,1,2],
                         data=[2,1,-3,0,1.5,3,1,.2],valueFormat=dict(unit="个",precision=0))]))
        r, = w.series_renderers
        pos = r._hits[1][1]["pos"]
        info = w.item_at(pos)
        self.assertIsNone(info["sourceIndex"])
        self.assertEqual(info["rawValue"],4)
        self.assertEqual(info["sourceIndices"],[0,1,4,6])
        w._resolve_tooltip(pos)
        self.assertEqual(w.tooltip._lines[-1][-1],"[1, 2]  4 个")
        info["sourceIndices"].clear()
        self.assertEqual(w.item_at(pos)["sourceIndices"],[0,1,4,6])
        w.append_series_data(0,[2.,.3],sequence=1,capacity=8)
        w._layout_all()
        summary = w.export_data("summary")["series"][0]
        for i, indices in enumerate(([1,5,7],[2,4,6])):
            hit = w.item_at(r._hits[i][1]["pos"])
            self.assertEqual(hit["sourceOffset"],2)
            self.assertEqual(hit["sourceIndices"],indices)
            self.assertEqual(summary["data"][i]["sourceIndices"],indices)
        w.set_series_data(0,[np.nan, .5, np.nan, .25, 0, 2., 4])
        w._layout_all()
        self.assertEqual(w.item_at(r._hits[0][1]["pos"])["sourceIndices"],[1,3,4])

    def test_density_narrow_and_gap(self):
        w = self.view(dict(animation=False, tooltip=dict(trigger="axis"), series=[
            dict(type="histogram",density=True,data=[[1.,1.0000000000001,1],[1.5,2.,3]])]))
        r, = w.series_renderers
        w._resolve_tooltip(r._hits[0][1]["pos"])
        self.assertIn("1.0000000000001",w.tooltip._lines[-1][-1])
        self.assertIsNone(r._axis_value_at(r._coord.map_point(1.3,1)))
        self.assertEqual(w.item_at(r._hits[0][1]["pos"])["sourceIndex"],0)

    def test_reverse_missing(self):
        w = self.view(dict(animation=False,xAxis=dict(type="value",min=4,max=0),
            tooltip=dict(trigger="axis",valueFormat=dict(missingText="缺测")),
            series=[dict(type="line",data=np.array([[0.,1.],[1.,2.],[2.,np.nan],[3.,4.]]))]))
        w._resolve_tooltip(w.primary_coord().map_point(2,3))
        self.assertEqual(w.tooltip._lines[-1][-1],"缺测")


if __name__ == "__main__":
    unittest.main(verbosity=2)
