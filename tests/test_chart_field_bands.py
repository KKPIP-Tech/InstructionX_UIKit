# -*- coding: utf-8 -*-
"""等值分段的区间方向、有限精度、颜色更新及原生帧。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.field_plane import MAX_CUTS, numeric_range
from InstructionX_UIKit.charts.intensity import Scale
from InstructionX_UIKit.theme import T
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

    def test_precision(self):
        palette = [T("color.danger")]
        def allowed(data,levels):
            z = np.array(data)
            v = np.isfinite(z)
            scale = Scale(dict(colorScale=dict(type="piecewise",levels=levels,
                          min=0,max=100)),z,v,palette)
            return numeric_range(z,v,scale)
        self.assertTrue(allowed([25,80],np.arange(MAX_CUTS)+1))
        self.assertFalse(allowed([25,80],np.arange(MAX_CUTS+1)+1))
        self.assertFalse(allowed([25,80],[28,28.00000001]))
        self.assertFalse(allowed([25.-1.e-9,30],[25.]))
        self.assertTrue(allowed([25.,30],[25.]))

    def test_intervals(self):
        x = np.linspace(0.,100.,73)
        y = np.linspace(-1.,1.,45)
        z = np.broadcast_to(x,(len(y),len(x))).copy()
        z[4:9,21:34] = np.nan
        data = dict(x=x,y=y,values=z)
        def config(levels):
            return dict(animation=False,series=[dict(type="contour",data=data,filled=True,
                    showLines=False,levels=levels,colorScale=dict(min=0,max=100))],
                    xAxis=dict(min=0,max=100,type="value"),yAxis=dict(min=-1,max=1,type="value"))
        a = self.view(config([0,20,25,47,80,100]))
        a.show()
        QTest.qWait(160)
        def pixels(img):
            q = img.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(q.constBits(),np.uint8).reshape(q.height(),q.width(),4).astype("i")
        old = None
        for levels in (None,[0,100],[1,5,10,29,50,67,77,82,90],list(range(1,65))):
            if levels:
                a.set_option(config(levels))
            QTest.qWait(90)
            live = a.grab().toImage()
            base = a.export_image()
            rect,d = a.primary_coord().plot,live.devicePixelRatio()
            top,left = int(rect.top()*d)+5,int(rect.left()*d)+5
            bottom,right = int(rect.bottom()*d)-5,int(rect.right()*d)-5
            raw,ref = [pixels(img)[top:bottom,left:right] for img in (live,base)]
            delta = np.max(abs(raw-ref),axis=2)
            self.assertLess(np.mean(delta>12),.012)
            if old is not None:
                self.assertGreater(abs(old-raw).mean(),5.)
            old = raw
            manager = getattr(a._viewport,"field_passes",None)
            if manager:
                self.assertIsNone(manager.error)
                self.assertIsNone(manager.layers[0].frame._image)
                self.assertEqual(manager.stats["values"],z.size*4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
