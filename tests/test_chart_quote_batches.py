# -*- coding: utf-8 -*-
"""检查局部重建量价时历史块的复用边界与屏幕几何。"""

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

    def test_tiles(self):
        n = 6100
        candles = [[13.,14.+(i%5),9.+i%3,19.+i%11] for i in range(n)]
        volumes = [100+i%4 for i in range(n)]
        a,b = t.price_volume(list(map(str,range(n))),candles,volumes,names=("p","v"))
        for opt,values in ((a,[[13.,20.,10.,31.]]),(b,[dict(value=300,up=True)])):
            opt.update(animation=False,yAxis=dict(type="value",min=0,max=32 if opt is a else 9000))
            w = self.view(opt)
            r = w.series_renderers[0]
            older = r._quote_batches[1]
            r._geometry.canvas()
            self.assertTrue(w.patch_series_data(0,dict(start=n-1,end=n,rows=values),
                                                base_revision=0,revision=1))
            w._layout_all()
            new = r._quote_batches[1]
            self.assertIs(older[0],new[0])
            self.assertIsNot(older[-1],new[-1])
            self.assertIsNotNone(new[0].scene)
            ref = self.view(w.option())
            target = ref.series_renderers[0]
            for start,end in ((0,n-1),(1100,5999),(6048,6099)):
                for view in (w,ref):
                    view.set_view_range(start,end)
                    view._layout_all()
                self.assertEqual(w.export_image(),ref.export_image())
                self.assertEqual([a[0] for a in r._geometry.canvas().commands],
                                 [a[0] for a in target._geometry.canvas().commands])
                self.assertEqual(r._hits,target._hits)
                self.assertEqual(r.value_at_index(end-start),target.value_at_index(end-start))
                self.assertEqual(r._quote_groups,target._quote_groups)
            self.assertIsNone(r._quote_batches)


if __name__ == "__main__":
    unittest.main(verbosity=2)
