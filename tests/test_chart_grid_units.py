# -*- coding: utf-8 -*-
"""三维显示倍率不能改变物理刻度和定位读数。"""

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
from InstructionX_UIKit.theme import T
from InstructionX_UIKit.charts.axes import chart_font
from InstructionX_UIKit.charts.three.grid import axis_layout, _calibration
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

    def labels(self,w,axis,face):
        w.resize(980,740)
        w.camera.align(face,flip=False)
        w._layout_children()
        fm = QFontMetricsF(chart_font(T("font.xs")))
        labels,_ = axis_layout(w,w.projection(),fm)
        return {float(s) for a,n,s,r in labels if not n and a==axis}

    def test_height(self):
        w = self.view(t.terrain(dict(x=[0,10],y=[0,10],Z=[[10,13],[13,16]]),
                                baseline=10.,exaggeration=2.))
        for face in ("-Y","+Y","+X","-X"):
            height = self.labels(w,2,face)
            self.assertTrue({12.,14.}<=height)
            self.assertTrue(all(10<=x<=16 for x in height))
        self.assertEqual(w._bounds[1,2],22)
        w.camera.align("+Z",flip=False)
        hit = w.item_at(w.project([5,5,16]))
        np.testing.assert_allclose(hit["original"],[5,5,13])
        w.update_series(0,dict(wireframe=True,showEdges=True))
        hit = w.item_at(w.project([0,0,10]))
        self.assertEqual(hit["original"][2],10)

    def test_time_and_mixed(self):
        cfg = t.waterfall([1,15],[10,16],[[1,9],[0,10]],spacing=2.)
        w = self.view(cfg)
        self.assertEqual(_calibration(w),{1:(10.,2.)})
        times = self.labels(w,1,"+Z")
        self.assertTrue({12.,14.}<=times)
        self.assertTrue(all(10<=x<=16 for x in times))
        # 两个图层显示倍率不一致时不以某一层改写所有坐标。
        w.update_option(dict(series=cfg["series"]+[dict(type="scatter3D",data=[[3.,15.,1.]])]))
        self.assertEqual(_calibration(w),{})
        w.update_series(1,dict(visible=False))
        self.assertEqual(_calibration(w),{1:(10.,2.)})
        w.set_series_data(0,[[14,1,4],[17,4,3]])
        self.assertEqual(_calibration(w),{1:(14.,2.)})


if __name__ == "__main__":
    unittest.main(verbosity=2)
