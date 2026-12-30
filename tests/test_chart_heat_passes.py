# -*- coding: utf-8 -*-
"""传统热图的视觉间隙、重叠拾取和缩小数据集后的资源释放。"""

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

    def test_grid(self):
        def axis(n):
            return dict(type="category",data=list(map(str,range(n))))
        x,y = np.meshgrid(np.arange(36),np.arange(22))
        z = np.sin(x*.21)+np.cos(y*.53)
        data = np.column_stack((x.ravel(),y.ravel(),z.ravel())).tolist()
        data.append([2,5,4])
        w = self.view(dict(animation=False,xAxis=axis(36),yAxis=axis(22),
                           series=[dict(name="热图",type="heatmap",data=data)]))
        w.show()
        QTest.qWait(140)
        r = w.series_renderers[0]
        c = w.primary_coord()
        self.verify(w,len(data))
        for cell in r._cells[::17]:
            pt = cell["rect"].center()
            expected = next(s["index"] for s in reversed(r._cells)
                            if s["rect"].adjusted(-1,-1,1,1).contains(pt))
            self.assertEqual(w.item_at(pt)["dataIndex"],expected)
        hit = w.item_at(c.map_point(2,5))
        self.assertEqual(hit["dataIndex"],len(data)-1)
        self.assertTrue(w.set_cursor(30))
        QTest.qWait(90)
        self.assertEqual(w.item_at(c.map_point(11,9))["dataIndex"],335)
        self.assertTrue(w.set_series_data(0,[[2,5,-1]]))
        w._layout_all()
        QTest.qWait(100)
        self.assertEqual(w.item_at(c.map_point(2,5))["dataIndex"],0)
        self.assertIsNone(w.item_at(c.map_point(11,9)))
        p = getattr(w._viewport,"field_passes",None)
        if p:
            self.assertFalse(p.layers)


if __name__ == "__main__":
    unittest.main(verbosity=2)
