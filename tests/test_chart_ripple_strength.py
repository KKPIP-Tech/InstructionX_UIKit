# -*- coding: utf-8 -*-
"""受控静态环与原有计时路径相互独立。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor
from InstructionX_UIKit.charts.cartesian_style import enabled, geometry
from InstructionX_UIKit.charts.primitives import Shape,Label
from InstructionX_UIKit.charts.canvas_map import _CanvasStyled
from InstructionX_UIKit.charts.templates import percent_bar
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

    def test_frozen_strength(self):
        s = dict(type="effectScatter",data=[dict(value=[1,2],phase=.1),dict(value=[2,1],phase=.7)],
                 rippleEffect=dict(static=True,strength=.25,scale=3.,indices=[1]))
        w = self.view(dict(series=[s],xAxis=dict(min=0,max=3),yAxis=dict(min=0,max=3),
                           chartStyle=dict(preset="monitor"),animation=False))
        r = w.series_renderers[0]
        self.assertIsNone(r._timer)
        self.assertEqual(len(geometry(r,1.).items),3)
        im = w.export_image()
        w.set_series_data(0,[dict(value=[1,2],phase=.6),dict(value=[2,1],phase=.25)])
        self.assertEqual(w.export_image(),im)
        w.update_series(0,dict(rippleEffect=dict(strength=0.)))
        w._layout_all()
        self.assertEqual(len(geometry(w.series_renderers[0],1.).items),2)
        with self.assertRaises(ValueError):
            w.update_series(0,dict(rippleEffect=dict(strength=1.2)))
        w.set_option(dict(series=[s],xAxis=dict(min=0,max=3),yAxis=dict(min=0,max=3),animation=False))
        self.assertIsNotNone(w.series_renderers[0]._timer)


if __name__ == "__main__":
    unittest.main(verbosity=2)
