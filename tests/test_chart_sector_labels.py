# -*- coding: utf-8 -*-
"""环心构成的占比、命中、无分母和窄屏标签。"""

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

    def sectors(self,values,**fields):
        opt = dict(type="pie",chartMode="sectors",name="E",data=values,**fields)
        return self.view(dict(series=[opt],keyboardNavigation=True,animation=False))

    def test_sources_total_and_gap(self):
        w = self.sectors([1,36,2,61],minPercent=4,otherLabel="低占比",padAngle=2)
        r = w.series_renderers[0]
        self.assertEqual(len(r._hits),3)
        shape,last = r._hits[-1]
        self.assertEqual((last["value"],last["sourceIndices"],last["percent"]),(3,[0,2],3.))
        self.assertEqual(value_text(w,r,last),"3   ·   3%")
        self.assertEqual([pair[1]["total"] for pair in r._hits],[100]*3)
        self.assertTrue(shape.contains(last["pos"]))
        self.assertEqual(w.item_at(last["pos"])["name"],"低占比")
        self.assertEqual(w.item_at(r._legend[1][0].center())["value"],61)
        QTest.keyClick(w,Qt.Key_End)
        self.assertEqual(w.focused_item()["value"],3)
        r.activate_item(last)
        w._layout_all()
        self.assertTrue(r._hits[-1][1]["selected"])
        self.assertEqual(w.option()["series"][0]["data"],[1,36,2,61])

    def test_empty_and_full(self):
        w = self.sectors([0,7,0],emptyText="未用")
        r = w.series_renderers[0]
        self.assertEqual(w.item_at(r._hits[0][1]["pos"])["percent"],100.)
        self.assertIsNone(w.item_at(r._hits[0][0].boundingRect().center()))
        w.set_series_data(0,[0,0,0])
        w._layout_all()
        self.assertFalse(r._hits)
        self.assertFalse(r._legend)
        self.assertEqual([item.text for item in r._geometry.items if isinstance(item,Label)],["未用"])
        with self.assertRaises(ValueError):
            w.set_series_data(0,[3,-2])
        self.assertEqual(w.option()["series"][0]["data"],[0,0,0])

    def test_narrow(self):
        w = self.sectors([dict(name="长标签"*9,value=1+i) for i in range(8)],
                         label=dict(position="outside"),labelLine=dict(width=2,length=8))
        for size in [(266,338),(531,260),(820,434)]:
            w.resize(*size)
            w._layout_all(force=True)
            g = w.series_renderers[0]._geometry
            rs = [item.rect for item in g.items if isinstance(item,Label)]
            self.assertTrue(rs)
            for i,rect in enumerate(rs):
                self.assertTrue(g.plot.contains(rect))
                self.assertFalse(any(rect.intersects(b) for b in rs[i+1:]))
            self.assertFalse(w.export_image(dpr=1.25).isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
