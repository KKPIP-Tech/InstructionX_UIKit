# -*- coding: utf-8 -*-
"""比较逐行修订和整图重建的量价峰值、原行回查、停牌列和整批拒绝。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from InstructionX_UIKit.charts import templates as t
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

    def market(self):
        n = 3017
        p = [[20.,21.+i%3,17.-i%5,28.+i%7] for i in range(n)]
        v = [float(i%19) for i in range(n)]
        for i in (0,1,7,9,10,11,932,1601,2941,3016):
            p[i] = v[i] = None
        a,b = t.price_volume([str(i) for i in range(n)],p,v,names=("p","v"))
        b["series"][0].update(gridIndex=1,yAxisIndex=1)
        return dict(animation=False,xAxis=a["xAxis"],grid=[dict(top=0,height="60%"),
                   dict(top="61%",height="39%")],yAxis=[dict(gridIndex=i) for i in (0,1)],
                   series=[dict(s,frameGroup=1) for s in (a["series"][0],b["series"][0])])

    def test_revision(self):
        w = self.view(self.market())
        for seq,(j,high,amount) in enumerate(((590,9000.,1.e6),(590,33.,3.),
                                             (8,70.,72.),(3015,66.,1777.)),1):
            patch = {"p":dict(start=j,end=j+1,rows=[[18.,25.,17.,high]]),
                     "v":dict(start=j,end=j+1,rows=[dict(up=True,value=amount,open=18.,close=25.)])}
            self.assertTrue(w.patch_frame(patch,base_revision=seq-1,revision=seq,sequence=seq,timestamp_ns=seq))
            r,v = w.series_renderers
            self.assertEqual(r.data_view().start,j if seq>1 else 0)
            self.assertFalse(r.data_view().low.flags.writeable)
            self.assertIs(type(w.option()["series"][0]["data"]),list)
            self.assertIs(type(w.export_data()["series"][1]["data"]),list)
            ref = self.view(w.option())
            for lo,hi in ((0,3016),(4,2569),(j-2,j+1)):
                for view in (w,ref):
                    view.set_view_range(lo,hi)
                    view._layout_all()
                for a,b in zip(w.series_renderers,ref.series_renderers):
                    self.assertEqual(a._quote_groups,b._quote_groups)
                    self.assertEqual(a.value_at_index(j-lo),b.value_at_index(j-lo))
                    self.assertEqual(a._coord.y_axis.vmax,b._coord.y_axis.vmax)
                self.assertEqual(w.export_image(),ref.export_image())
            before = w.data_status(),w.option()
            patch["v"]["rows"][0]["value"] = -3
            patch["p"]["rows"][0][3] = 1000.
            with self.assertRaisesRegex(ValueError,"成交量"):
                w.patch_frame(patch,base_revision=seq,revision=seq+1,sequence=seq+1,timestamp_ns=seq+1)
            self.assertEqual(before,(w.data_status(),w.option()))
            patch["p"]["rows"][0][3] = 1.
            with self.assertRaisesRegex(ValueError,fr"data\[{j}\]"):
                w.patch_frame(patch,base_revision=seq,revision=seq+1,sequence=seq+1,timestamp_ns=seq+1)
            self.assertEqual(before,(w.data_status(),w.option()))

    def test_integer_high(self):
        w = self.view(self.market())
        high = 2**54+3
        patch = dict(start=888,end=889,rows=[[7,8,3,high]])
        self.assertTrue(w.patch_series_data("p",patch,base_revision=0,revision=1))
        w._layout_all()
        r = w.series_renderers[0]
        self.assertEqual(max(v["value"][3] for v in r._quote_groups),high)
        self.assertIs(type(r.data()),list)
        self.assertEqual(r.data()[888][-1],high)


if __name__ == "__main__":
    unittest.main(verbosity=2)
