# -*- coding: utf-8 -*-
"""纵横两种象形容量图共用数据单位。"""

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

    def test_slots_and_partial(self):
        for horizontal in (True,False):
            kind = dict(type="category",data=["Q","R","S","T"])
            val = dict(type="value")
            x,y = (val,kind) if horizontal else (kind,val)
            item = dict(type="pictorialBar",chartMode="capacity",symbol="circle",symbolMargin=2.,
                        symbolUnit=10,capacity=100,data=[0,32,99,100],availableLabel="空位 ")
            w = self.view(dict(series=[item],xAxis=x,yAxis=y,animation=False,keyboardNavigation=True))
            r = w.series_renderers[0]
            self.assertEqual(len(r._hits),4)
            self.assertEqual(r._hits[0][1]["emptySlots"],10)
            self.assertEqual(r._hits[-1][1]["emptySlots"],0)
            rect,hit = r._hits[1]
            self.assertEqual((hit["used"],hit["available"],hit["emptySlots"]),(32,68,6))
            self.assertAlmostEqual(hit["remainder"],2.)
            self.assertIn("空位 68",value_text(w,r,hit))
            self.assertEqual(w.item_at(rect.center())["capacity"],100)
            self.assertFalse(w.export_image().isNull())
            with self.assertRaises(ValueError):
                w.set_series_data(0,[4,1,101,5])
            w.update_series(0,dict(data=[.3],capacity=1.,symbolUnit=.1))
            w._layout_all()
            hit = w.series_renderers[0]._hits[0][1]
            self.assertEqual((hit["filledSlots"],hit["remainder"]),(3,0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
