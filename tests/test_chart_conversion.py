# -*- coding: utf-8 -*-
"""漏斗转化率沿用宿主输入的步骤次序。"""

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

    def stages(self,denom,values):
        opts = dict(type="funnel",chartMode="conversion",data=values,denominator=denom)
        return self.view(dict(series=[opts],keyboardNavigation=True,animation=False))

    def test_two_denominators(self):
        for mode,expected in (("first",30.),("previous",60.)):
            w = self.stages(mode,[200,100,60])
            shape,info = w.series_renderers[0]._hits[2]
            self.assertEqual(w.item_at(shape.center())["percent"],expected)
            self.assertEqual((info["previousShare"],info["totalShare"]),(.6,.3))
            QTest.keyClick(w,Qt.Key_End)
            self.assertEqual(w.focused_item()["value"],60)
            self.assertTrue(value_text(w,w.series_renderers[0],info).endswith(f"{int(expected)}%"))

    def test_zero_divisor(self):
        w = self.stages("previous",[8,0,5,0])
        r = w.series_renderers[0]
        self.assertEqual([h["percent"] for _,h in r._hits],[100.,0.,None,0.])
        self.assertEqual(r._hits[2][1]["totalShare"],5/8)
        self.assertTrue(value_text(w,r,r._hits[2][1]).endswith("—"))
        w.set_series_data(0,[0,0,0])
        w._layout_all()
        self.assertIsNone(r._hits[2][1]["percent"])
        self.assertFalse(w.export_image(size=(246,326),dpr=1.25).isNull())
        with self.assertRaises(ValueError):
            w.update_series(0,dict(denominator="unknown"))
        self.assertEqual(w.option()["series"][0]["denominator"],"previous")


if __name__ == "__main__":
    unittest.main(verbosity=2)
