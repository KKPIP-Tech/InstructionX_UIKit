# -*- coding: utf-8 -*-
"""箱线图状态与源样式分离。"""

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

    def test_select_and_restore(self):
        branch = dict(type="boxplot",data=[[1,2,4,6,7]],whiskerStyle=dict(width=2),
                      select=dict(whiskerStyle=dict(width=4),medianLineStyle=dict(width=6)))
        w = self.view(dict(chartStyle=dict(preset="analysis"),series=[branch],animation=False))
        r = w.series_renderers[0]
        self.assertTrue(w.set_series_selected(0,True))
        self.assertEqual((r.opt["whiskerStyle"]["width"],r.opt["medianLineStyle"]["width"]),(4,6))
        self.assertTrue(w.set_series_selected(0,False))
        self.assertEqual(r.opt["whiskerStyle"]["width"],2)
        self.assertNotIn("medianLineStyle",r.opt)
        self.assertNotIn("medianLineStyle",branch)


if __name__ == "__main__":
    unittest.main(verbosity=2)
