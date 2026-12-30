# -*- coding: utf-8 -*-
"""屏幕的固定色标与导出图使用同一量程。"""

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

    def test_same_scale(self):
        w = self.view(dict(animation=False,chartStyle=dict(preset="analysis"),
                           xAxis=dict(type="category",data=["甲","乙"]),yAxis=dict(type="category",data=["丙"]),
                           series=[dict(type="heatmap",data=[[0,0,3.],[1,0,6.]],colorScale={})]))
        w.set_series_data(0,[[0,0,4.],[1,0,5.]])
        w._layout_all()
        r, = w.series_renderers
        self.assertEqual(r._cell_domain,(3.,6.))
        for ratio in (1.,1.25,1.5,2.):
            im = w.export_image(dpr=ratio)
            for cell in r._cells:
                self.assertEqual(cell["color"].rgb(),im.pixelColor((cell["rect"].center()*ratio).toPoint()).rgb())


if __name__ == "__main__":
    unittest.main(verbosity=2)
