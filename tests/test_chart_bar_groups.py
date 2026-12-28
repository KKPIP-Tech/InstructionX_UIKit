# -*- coding: utf-8 -*-
"""水平与垂直排程按原始顺序分道，比较矩阵和行列表。"""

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

    def test_compare(self):
        category = dict(type="category",data=list(map(str,range(16))))
        axis = dict(min=-1,max=26)
        x = np.arange(132,dtype=float)
        data = np.column_stack(((x*13+1)%16,x%31-2,x%31+7))
        data[0,1:] = [-4,30]
        for hor in (True,False):
            s = dict(type="rangeBar",data=data,itemStyle=dict(borderWidth=.7,opacity=.9))
            w = self.view(dict(animation=False,xAxis=axis if hor else category,
                               yAxis=category if hor else axis,series=[s]))
            r = w.series_renderers[0]
            w.show()
            QTest.qWait(120)
            self.verify(w,len(r._hits))
            shown = list(r._hits)
            for shape,hit in shown:
                self.assertEqual(w.item_at(hit["pos"])["id"],hit["id"])
            self.assertTrue(w.set_series_data(0,data.tolist()))
            w._layout_all()
            self.assertEqual(len(shown),len(r._hits))
            for (_,a),(_,b) in zip(shown,r._hits):
                for k in ("value","id","lane","pos","category","name"):
                    self.assertEqual(a[k],b[k])
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
