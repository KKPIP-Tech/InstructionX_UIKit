# -*- coding: utf-8 -*-
"""区间带的真实像素、设备分段、缺测和视窗裁剪。"""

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

    def verify(self,w,expected,mean=2.,over=.005):
        QTest.qWait(135)
        p = getattr(w._viewport,"field_passes",None)
        if p:
            self.assertIsNone(p.error)
            self.assertIsNone(p.layers[0].frame._image)
            self.assertEqual(len(p.layers[0].old),expected)
        images = (w.grab().toImage(),w.export_image())
        r,d = w.primary_coord().plot,images[0].devicePixelRatio()
        def pixels(img):
            q = img.convertToFormat(QImage.Format_RGBA8888)
            a = np.frombuffer(q.constBits(),np.uint8).reshape(q.height(),q.width(),4)
            return a[round(r.top()*d)+4:round(r.bottom()*d)-4,
                     round(r.left()*d)+4:round(r.right()*d)-4].astype("i")
        delta = np.max(abs(pixels(images[0])-pixels(images[1])),axis=2)
        self.assertLess(delta.mean(),mean)
        self.assertLess(np.mean(delta>64),over)

    def test_stroke(self):
        x = np.arange(20000)
        f = np.sin(x*.013)+.35*np.cos(x*.033)
        data = np.column_stack((x,f-.3,f+.3))
        data[5100:6700,1:] = np.nan
        data[11711,1] = -2.
        data[11712,2] = 2.
        s = dict(type="rangeArea",data=data,name="范围")
        w = self.view(dict(animation=False,xAxis=dict(min=0.,max=19999.),yAxis=dict(min=-2.,max=2.),
                           series=[s]))
        w.resize(1300,690)
        w.show()
        QTest.qWait(150)
        r = w._series[0]
        self.assertIsNone(r._info(5678))
        self.assertEqual(r._info(11711)["low"],-2.)
        self.verify(w,3*sum(len(q)-1 for q in r._runs))
        self.assertIn(11712,r._runs[-1])
        p = getattr(w._viewport,"field_passes",None)
        if p:
            batch = p.layers[0].old
            self.assertTrue(np.all(batch[:,0]<batch[:,2]))
            left,right = r._rows.px[5099],r._rows.px[6700]
            self.assertFalse(np.any((batch[:,0]<right-1)&(batch[:,2]>left+1)))
        w.set_view_range(6700,15750)
        QTest.qWait(100)
        mgr = getattr(w._viewport,"field_passes",None)
        if mgr:
            self.assertLess(len(mgr.layers[0].old),3*sum(len(q)-1 for q in r._runs))
            self.assertGreater(len(mgr.layers[0].old),1500)
        self.verify(w,len(mgr.layers[0].old) if mgr else 0)
        self.assertIsNone(r._info(5500))
        self.assertEqual(r._info(11712)["high"],2.)


if __name__ == "__main__":
    unittest.main(verbosity=2)
