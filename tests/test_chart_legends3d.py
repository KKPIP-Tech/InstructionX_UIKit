# -*- coding: utf-8 -*-
"""气泡面积标尺、颜色单位和跨视角图例位置。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three.geometry import build_object
from InstructionX_UIKit.charts.three import templates as t
from PySide6.QtGui import QFontMetricsF
from PySide6.QtCore import QRectF
from InstructionX_UIKit.charts.three.callouts import callouts
from InstructionX_UIKit.charts.three.grid import axis_layout
from InstructionX_UIKit.charts.axes import chart_font
from InstructionX_UIKit.theme import T
import json
from InstructionX_UIKit.charts.three.legends import vertical_bounds,area_key
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_area(self):
        w = self.view(t.bubble([["a",0,0,0,25],["b",1,1,1,100]],area_range=(0,100),
                               sizes=(0,40),unit="项",colorScale=dict(min=0,max=100,unit="样本")))
        w.resize(1024,522)
        w._layout_children()
        fm = QFontMetricsF(chart_font(T("font.xs")))
        entries = area_key(w,w.projection(),fm,[],[])
        np.testing.assert_allclose([d for _,_,d,_,_ in entries],[40,np.sqrt(800),0])
        self.assertEqual([item[-1] for item in entries],["100 项","50 项","0 项"])
        self.assertFalse(any(bounds.intersects(QRectF(w.navigator.geometry())) for bounds,*_ in entries))
        img = w.export_image()
        self.assertEqual(json.loads(img.text("areaLegends"))[0]["diameters"],[0,40])
        self.assertEqual(json.loads(img.text("colorScales"))[0]["unit"],"样本")
        w.update_option(dict(viewNavigator=dict(position="topLeft")))
        self.assertFalse(area_key(w,w.projection(),fm,[],[]))
        w.update_option(dict(viewNavigator=dict(position="bottomRight")))
        self.assertLess(vertical_bounds(w)[1],w.navigator.geometry().top())
        w.update_option(dict(viewNavigator=dict(position="topRight")))
        self.assertGreater(vertical_bounds(w)[0],w.navigator.geometry().bottom())
        w.camera.wheel(3)
        w.camera.wheel(3)
        self.assertFalse(area_key(w,w.projection(),fm,[],[]))
        self.assertIn("100",w.export_image().text("legend"))

    def test_tiny(self):
        w = self.view(t.bubble([["a",0,0,0,1]],area_range=(0,10),sizes=(4,16)))
        w.resize(230,185)
        w._layout_children()
        for pos in ("topLeft","bottomLeft","topRight","bottomRight"):
            w.update_option(dict(title="示例标题"*15,viewNavigator=dict(position=pos)))
            self.assertFalse(w.export_image(include_navigator=True).isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
