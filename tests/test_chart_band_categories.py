# -*- coding: utf-8 -*-
"""核对同名及隐式类目的逐列采样、双边极值、缺口与缩放像素。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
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

    def test_same_columns(self):
        n = 4581
        x = np.arange(n)
        a = np.column_stack([x,2.*np.cos(x*.1),3.+np.sin(x*.15)])
        a[1000:1006,1] = np.nan
        a[3792,2] = 19
        for categories in ([],["甲","乙","甲"]*(n//3)):
            def band(data):
                return self.view(dict(animation=False,xAxis=dict(type="category",data=categories),
                                      series=[dict(type="rangeArea",name="带",data=data)]))
            w,ref = band(a),band(a.tolist())
            r,t = w.series_renderers[0],ref.series_renderers[0]
            self.assertTrue(r._numeric)
            self.assertFalse(t._numeric)
            for start,end in ((0,n-1),(812,n-5),(994,1011)):
                for v in (w,ref):
                    v.set_view_range(start,end)
                    v._layout_all()
                self.assertEqual(r._runs,t._runs)
                self.assertEqual(r.value_at_index(3),t.value_at_index(3))
                self.assertEqual(r._info(3792),t._info(3792))
                self.assertEqual(w.export_image(),ref.export_image())
                self.assertIsNone(r._info(1003))


if __name__ == "__main__":
    unittest.main(verbosity=2)
