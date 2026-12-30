# -*- coding: utf-8 -*-
"""状态时间图真实设备斜纹、裁剪、合并和按原始记录命中。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_workspace import dispose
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
        self.addCleanup(dispose, w)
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
            self.assertGreater(len(p.layers[0].old),expected)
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

    def test_status(self):
        rows = [[j,i,i+1,["在线","在线","离线","未知"][(i+j)%4]] for j in range(15) for i in range(72)]
        s = dict(name="设备",type="statusTimeline",data=rows,
                 hatchedStates=["未知"],itemStyle=dict(borderWidth=1.,opacity=.83))
        w = self.view(dict(animation=False,xAxis=dict(min=0,max=72),
                           yAxis=dict(type="category",data=list(map(str,range(15)))),series=[s]))
        w.show()
        QTest.qWait(100)
        r = w._series[0]
        self.verify(w,len(r.merged))
        self.assertEqual(w.item_at(r.point(3,4.6))["state"],"未知")
        self.assertEqual(w.item_at(r.point(3,4.6))["dataIndex"],220)
        w.set_view_range(7.5,38.2)
        QTest.qWait(85)
        self.verify(w,15*21)
        self.assertTrue(w.submit_frame({"设备":rows[:360]},sequence=3,timestamp_ns=3))
        QTest.qWait(85)
        self.verify(w,5*21)


if __name__ == "__main__":
    unittest.main(verbosity=2)
