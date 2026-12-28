# -*- coding: utf-8 -*-
"""流线的箭头方向、断点、极端缩放和实时帧。"""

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
from PySide6.QtCore import QRectF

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

    def test_trace(self):
        t = np.linspace(-2.,2.,301)
        z = 2.+np.sin(t)
        z[120:140] = np.nan
        path = dict(id="s1",seed=[-2.,-1.],points=np.column_stack([t,t*.5,z]))
        series = dict(type="streamline",data=[path],unit="mm",arrowInterval=62.,
                      lineStyle=dict(width=2.,opacity=.8),colorScale=dict(min=1.,max=3.))
        w = self.view(dict(animation=False,series=[series]))
        w.show()
        QTest.qWait(220)
        renderer = w._series[0]
        c = w.primary_coord()
        self.assertEqual(len(renderer._hits),279)
        for u in (.0,1.4,-1.5):
            hit = w.item_at(c.map_point(u,u*.5))
            self.assertEqual(hit["id"],"s1")
            self.assertEqual(hit["unit"],"mm")
            self.assertAlmostEqual(hit["value"],z[hit["segment"]])
        self.assertIsNone(w.item_at(c.map_point(-.28,-.14)))
        self.assertTrue(renderer.directions)
        self.assertTrue(all(a.x()>0 and a.y()<0 for p,a in renderer.directions))
        for k in (0,50,100,207):
            shape,point = renderer._hits[k]
            pos = point["pos"]
            self.assertTrue(shape.contains(pos))
            self.assertAlmostEqual(point["point"][0],t[point["segment"]])
        def pixels(img):
            q = img.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(q.constBits(),np.uint8).reshape(q.height(),q.width(),4).astype("i")
        def verify():
            QTest.qWait(90)
            p = getattr(w._viewport,"field_passes",None)
            if p:
                self.assertIsNone(p.error)
                self.assertIsNone(p.layers[0].frame._image)
                self.assertGreater(p.stats["instance_bytes"],279*28)
            live = w.grab().toImage()
            base = w.export_image()
            r,d = w.primary_coord().plot,live.devicePixelRatio()
            top,left = round(r.top()*d)+6,round(r.left()*d)+6
            bottom,right = round(r.bottom()*d)-6,round(r.right()*d)-6
            a,b = [pixels(f)[top:bottom,left:right] for f in (live,base)]
            delta = np.max(abs(a-b),axis=2)
            self.assertLess(delta.mean(),1.2)
            self.assertLess(np.mean(delta>64),.002)
        verify()
        w.set_view_range(-.5,1.)
        verify()
        self.assertTrue(w.set_series_data(0,[]))
        QTest.qWait(90)
        self.assertIsNone(w.item_at(c.map_point(0.,0.)))

    def test_zoom(self):
        from InstructionX_UIKit.charts.flow_segments import _ticks
        a,b = np.array([[-5000000.,20.]]),np.array([[5000000.,20.]])
        length = np.array([1.e7])
        pos = _ticks(a,b,length,length,QRectF(0.,0.,800.,480.),23.)
        self.assertLess(len(pos),40)
        self.assertGreater(len(pos),32)
        self.assertTrue(np.all((pos-11.5)%23.==0.))


if __name__ == "__main__":
    unittest.main(verbosity=2)
