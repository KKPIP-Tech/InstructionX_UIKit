# -*- coding: utf-8 -*-
"""非对称误差棒的中心、端帽、样本数和设备显示。"""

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

    def test_caps(self):
        x = np.arange(82,dtype=float)
        m = 3.+np.cos(x*.24)
        data = np.column_stack((x,m,m-1.3,m+2.9))
        s = dict(type="errorBar",name="离散",data=data,capWidth=5.,symbolSize=4.,
                 sampleCount=40,definition="范围",lineStyle=dict(width=1.3,color=T("color.danger"),opacity=.83))
        w = self.view(dict(animation=False,xAxis=dict(type="category",data=list(map(str,range(len(x))))),
                           yAxis=dict(min=0.,max=8.),series=[s]))
        w.show()
        QTest.qWait(130)
        self.verify(w,len(data)*4)
        r = w._series[0]
        shots = [h for _,h in r._hits]
        self.assertEqual(len(shots),len(x))
        for k in (1,3,27,61):
            self.assertEqual(w.item_at(shots[k]["pos"])["definition"],"范围")
        self.assertTrue(w.set_series_data(0,data.tolist()))
        w._layout_all()
        self.assertEqual(shots,[h for _,h in r._hits])


if __name__ == "__main__":
    unittest.main(verbosity=2)
