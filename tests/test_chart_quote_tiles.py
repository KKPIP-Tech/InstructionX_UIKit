# -*- coding: utf-8 -*-
"""原生设备密集行情与量柱的聚合源区间、缩放及像素。"""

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
from InstructionX_UIKit.charts import templates as t
from InstructionX_UIKit.charts.primitives import Geometry
from InstructionX_UIKit.charts.financial import build_rows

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

    def test_device(self):
        n = 20000
        x = np.arange(n)
        a = 92.+np.sin(x*.11)*7.
        b = 92.+np.sin(x*.23)*7.
        p = np.column_stack((a,b,np.minimum(a,b)-1.,np.maximum(a,b)+.9)).tolist()
        v = (100+62*np.cos(x*.242)).tolist()
        p[71:101] = [[95.,95.,95.,95.]]*30
        for i in (0,5,619,620,9515,17578):
            p[i] = v[i] = None
        price,amount = t.price_volume(list(map(str,x)),p,v,names=("主","副"))
        for opt,quantity in ((price,False),(amount,True)):
            opt.update(animation=False,yAxis=dict(min=0 if quantity else 80,max=7800 if quantity else 107))
            w = self.view(opt)
            w.resize(1892,590)
            w.show()
            QTest.qWait(140)
            for lo,hi in ((0,n-1),(11764,18314)):
                w.set_view_range(lo,hi)
                QTest.qWait(100)
                r = w._series[0]
                self.verify(w,512)
                g,hits = Geometry(r._geometry.plot),[]
                build_rows(r,g,r._quote_groups,hits,quantity)
                self.assertEqual(r._hits,hits)
                for box,tick in hits[::33]:
                    pos = box.boundingRect().center()
                    if r._geometry.plot.contains(pos):
                        self.assertEqual(r.hit_test(pos)["sourceRange"],tick["sourceRange"])
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
