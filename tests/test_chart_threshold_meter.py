# -*- coding: utf-8 -*-
"""目标与峰值不覆盖原始读数，表盘量程可以跨零。"""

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

    def meter(self,**extra):
        opt = dict(type="gauge",chartMode="thresholds",name="A",data=[dict(value=5,peak=9)],
                   min=-10,max=20,unit="V",target=11,peakLabel="峰",targetLabel="目标",
                   axisLine=dict(lineStyle=dict(color=[(.5,"color.success"),(1.,"color.danger")])))
        return self.view(dict(series=[{**opt,**extra}],keyboardNavigation=True,animation=False))

    def test_shared_readout(self):
        w = self.meter()
        r = w.series_renderers[0]
        hit = r._hits[0][1]
        self.assertEqual(hit["angle"],90.)
        self.assertEqual(value_text(w,r,hit),"5V   ·   峰 9V   ·   目标 11V")
        self.assertEqual(w.item_at(hit["pos"])["target"],11)
        QTest.keyClick(w,Qt.Key_Home)
        self.assertEqual(w.focused_item()["value"],5)
        w.set_series_data(0,[dict(value=39,peak=40,timestamp="13:15",stale=True)])
        w._layout_all()
        hit = r._hits[0][1]
        self.assertTrue(hit["outOfRange"])
        self.assertEqual((hit["angle"],hit["value"],hit["peak"]),(-45.,39,40))
        self.assertIn("13:15",[e.text for e in r._geometry.items if isinstance(e,Label)])
        self.assertFalse(w.export_image(size=(250,201),dpr=2).isNull())

    def test_reject_invalid(self):
        for bad in (dict(min=20),dict(target=float("nan")),dict(data=[1,2]),
                    dict(bandLabels=["A"]),dict(axisLine=dict(lineStyle=dict(color=[(.4,"red")])))):
            with self.assertRaises(ValueError):
                self.meter(**bad)
        w = self.meter()
        w.set_series_data(0,[])
        w._layout_all()
        self.assertFalse(w.series_renderers[0]._hits)


if __name__ == "__main__":
    unittest.main(verbosity=2)
