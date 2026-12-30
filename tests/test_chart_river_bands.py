# -*- coding: utf-8 -*-
"""主题河分项、总值、相邻曲线、色序与补报。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt,QPointF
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

    def test_order_and_totals(self):
        values = [["二",1,"甲"],["一",7,"乙"],["二",2,"甲"],["二",2,"乙"],["一",1,"甲"]]
        series = dict(type="themeRiver",chartMode="bands",data=values,seriesOrder=["乙","甲"],
                      timeOrder=["一","二"],totalLabel="合计",gap=2.,smooth=.9)
        w = self.view(dict(animation=False,series=[series],chartStyle=dict(preset="analysis")))
        r, = w.series_renderers
        self.assertEqual(r._totals,[8,5])
        self.assertEqual(r._hits[0][1]["name"],"乙")
        for shape,info in r._hits:
            self.assertTrue(shape.contains(info["pos"]))
            self.assertEqual(r.hit_test(info["pos"])["name"],info["name"])
        hit = r._hits[-1][1]
        self.assertEqual(hit["sourceIndices"],[0,2])
        self.assertEqual(hit["share"],.6)
        self.assertIn("合计 5",r.tooltip_value(hit))
        self.assertTrue(r.geometry(1.).canvas().commands)
        old = w.export_image()
        self.assertTrue(w.patch_series_data(0,dict(start=2,end=3,rows=[["二",6,"甲"]]),
                                            base_revision=0,revision=1))
        w._layout_all()
        self.assertEqual(r._totals,[8,9])
        self.assertNotEqual(old,w.export_image())
        with self.assertRaisesRegex(ValueError,"非负"):
            w.set_series_data(0,[["二",-1,"乙"]])
        self.assertEqual(r._totals,[8,9])
        with self.assertRaisesRegex(ValueError,"seriesOrder"):
            w.update_series(0,dict(seriesOrder=["丙","甲"]))

    def test_sparse(self):
        s = dict(type="themeRiver",chartMode="bands",data=[[0,5,"甲"],[0,4,"乙"]])
        w = self.view(dict(series=[s],animation=False))
        r, = w.series_renderers
        self.assertTrue(r.hit_test(r._hits[0][1]["pos"]))
        first = r._colors_by_name.copy()
        w.set_series_data(0,s["data"][::-1])
        w._layout_all()
        self.assertEqual(first,r._colors_by_name)
        for values in ([[0,0,"甲"]],[]):
            w.set_series_data(0,values)
            w._layout_all()
            self.assertEqual(r._hits,[])
            self.assertIsNone(w.item_at(QPointF(20,20)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
