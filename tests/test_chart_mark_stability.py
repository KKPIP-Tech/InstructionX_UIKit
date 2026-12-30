# -*- coding: utf-8 -*-
"""按几何变化刷新标线，统计变化仍需失效。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt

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

    def test_stable_and_dynamic(self):
        from InstructionX_UIKit.charts.canvas_marks import native_component_key
        for average in (False,True):
            mark = dict(type="average") if average else dict(yAxis=3)
            v = self.view(dict(animation=False,xAxis=dict(type="value",min=0,max=10),
                       yAxis=dict(min=-2,max=10),series=[dict(type="line",name="s",
                       markLine=dict(data=[mark,dict(xAxis=0)]),data=[0,1,2,3])]))
            m = v.components[0]
            first = native_component_key(v)
            if not average:
                def should_not_run():
                    raise AssertionError("固定坐标不依赖序列统计")
                m._points = should_not_run
            self.assertTrue(v.set_series_data(0,[4,5,6,7]))
            v._layout_all()
            second = native_component_key(v)
            self.assertEqual(first==second,not average)
            self.assertEqual(m._lines[0]["value"],5.5 if average else 3.)
            self.assertEqual(m._lines[1]["value"],0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
