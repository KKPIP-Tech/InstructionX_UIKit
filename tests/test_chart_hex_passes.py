# -*- coding: utf-8 -*-
"""核对密度图描边、缩放、键序和设备像素。"""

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

    def test_hex(self):
        v = np.random.default_rng(1317).random((12500,3))
        for width in (0.,1.35):
            s = dict(type="hexbin",radius=15.,data=v,
                     itemStyle=dict(borderWidth=width,borderColor=T("color.danger")))
            w = self.view(dict(animation=False,xAxis=dict(min=0,max=1),yAxis=dict(min=0,max=1),
                               series=[s]))
            w.show()
            QTest.qWait(135)
            r = w._series[0]
            self.verify(w,len(r._hits))
            it = next(t for _,t in r._hits if r._geometry.plot.contains(t["pos"]))
            self.assertEqual(tuple(w.item_at(it["pos"])["axial"]),it["axial"])
            w.set_view_range(.33,.6)
            QTest.qWait(100)
            self.verify(w,len(w._series[0]._hits))
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
