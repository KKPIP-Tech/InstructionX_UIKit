# -*- coding: utf-8 -*-
"""三维相机最大倍率时检验标题、色标及页脚边界。"""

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
from PySide6.QtCore import QSize, QRectF
from PySide6.QtGui import QImage, QColor
from InstructionX_UIKit.charts.three.device import _scissor
from InstructionX_UIKit.theme import T
from demo.chart_lab.atlas.catalog import resolve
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

    def test_scaled_bounds(self):
        self.assertEqual(_scissor(QRectF(16,34,591,371),QSize(695,433),QSize(1043,650)),
                         (24,42,887,557))
        self.assertEqual(_scissor(QRectF(-2,-3,900,1000),QSize(640,480),QSize(800,600)),
                         (0,0,800,600))

    @unittest.skipUnless(APP.platformName()=="windows","需要可用的 Windows QRhi 设备")
    def test_gpu_pixels(self):
        w = self.view(dict(series=[]))
        w.resize(695,433)
        w.show()
        for key in ("surface3D","bar3D","slice3D","volume3D"):
            option = resolve(key).source(0)
            option.update(camera=dict(zoom=8.),viewNavigator=dict(show=False),title=dict(text=key))
            w.set_option(option)
            QTest.qWait(205)
            self.assertTrue(w.capabilities()["deviceActive"],w.diagnostics())
            image = w._surface.grabFramebuffer().convertToFormat(QImage.Format_RGBA8888)
            width,height = image.width(),image.height()
            a = np.frombuffer(image.constBits(),np.uint8).reshape(height,width,4)
            bg = np.asarray(QColor(T("color.bg.base")).getRgb()[:3])
            ink = (np.abs(a[:,:,:3]-bg)>4).any(axis=2)
            y,x = np.ogrid[:height,:width]
            s = w.projection().plot
            sx,sy = width/w.width(),height/w.height()
            mask = ((x<s.left()*sx-1)|(x>=s.right()*sx+1)|
                    (y<s.top()*sy-1)|(y>=s.bottom()*sy+1))
            self.assertGreater(np.count_nonzero(ink[~mask]),width*height//8,key)
            self.assertFalse(ink[mask].any(),key)
            self.assertFalse(w.export_image().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
