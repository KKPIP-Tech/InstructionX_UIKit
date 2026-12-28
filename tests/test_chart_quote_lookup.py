# -*- coding: utf-8 -*-
"""逐列对照鼠标、键盘与枚举读数的原始交易范围。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt,QPointF
from InstructionX_UIKit.charts import templates as t
from InstructionX_UIKit.charts.quote_batches import _HitRows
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

    def test_lookup(self):
        n = 4097
        p = [[12.,11.+i%5,5.,18.+i%3] for i in range(n)]
        amounts = [i%6 for i in range(n)]
        for i in (5,7,86,87,88,89,978,2234,3378):
            p[i] = amounts[i] = None
        price,amount = t.price_volume(list(map(str,range(n))),p,amounts,names=["a","b"])
        ticks = t.ohlc_bar(list(map(str,range(n))),p,name="a")
        for opt in (price,amount,ticks):
            w = self.view(opt)
            r, = w.series_renderers
            for start,end in ((0,n-1),(817,2222),(3,140)):
                w.set_view_range(start,end)
                w._layout_all()
                self.assertIsInstance(r._hits,_HitRows)
                records = list(r._hits)
                self.assertEqual(r._hits[-3:],records[-3:])
                for path,_ in records[::4]:
                    box = path.boundingRect()
                    for pos in [box.center(),box.topLeft(),box.bottomRight(),box.center()+QPointF(.51,1.)]:
                        match = None
                        if r._geometry.plot.contains(pos):
                            match = next((info for shape,info in reversed(records) if shape.contains(pos)),None)
                        self.assertEqual(r.hit_test(pos),match)


if __name__ == "__main__":
    unittest.main(verbosity=2)
