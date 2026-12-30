# -*- coding: utf-8 -*-
"""缺项不落零，共同比较需同量纲。"""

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

    def compare(self,**fields):
        axes = [dict(name=key,min=-2,max=10,reference=[2,6],unit="V") for key in "ABCD"]
        groups = [dict(name="I",value=[4,1,None,3],symbol="diamond"),
                  dict(name="II",value=[2,6,8,-1],unit="V")]
        opt = dict(type="radar",chartMode="compare",data=groups,indicator=axes)
        return self.view(dict(series=[{**opt,**fields}],keyboardNavigation=True,animation=False))

    def test_probe_angle(self):
        w = self.compare()
        r = w.series_renderers[0]
        for j,(_,hit) in enumerate(r._hits):
            found = w.item_at(hit["pos"])
            self.assertEqual(found["dimension"],j)
            self.assertEqual(found["reference"],[2,6])
            self.assertTrue(r.hover_item(hit["pos"]))
            w._layout_all(force=True)
            self.assertEqual(r._axis,j)
        self.assertTrue(r.hover_item(None))
        QTest.keyClick(w,Qt.Key_Home)
        QTest.keyClick(w,Qt.Key_Right)
        QTest.keyClick(w,Qt.Key_Right)
        self.assertEqual(w.focused_item()["value"],[None,8])
        self.assertIn("I —",value_text(w,r,r._hits[2][1]))
        self.assertIn("II 8V",value_text(w,r,r._hits[2][1]))

    def test_invalid_unit_and_missing(self):
        w = self.compare(shape="circle")
        old = w.option()
        with self.assertRaises(ValueError):
            w.set_series_data(0,[dict(unit="m",value=[1,2,3,4])])
        with self.assertRaises(ValueError):
            w.set_series_data(0,[[1,2,3]])
        self.assertEqual(w.option(),old)
        self.assertFalse(w.export_image(size=(237,316),dpr=1.5).isNull())
        w.set_series_data(0,[[1,float("nan"),3,4]])
        w._layout_all()
        self.assertEqual(w.series_renderers[0]._hits[1][1]["value"],[None])


if __name__ == "__main__":
    unittest.main(verbosity=2)
