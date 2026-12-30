# -*- coding: utf-8 -*-
"""规则场数值纹理、掩码、色表、反向坐标和设备重建。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt,QEvent
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
import numpy as np
from InstructionX_UIKit.theme import T
from InstructionX_UIKit.charts.field_rhi import _dirty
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

    def test_regions(self):
        a = np.arange(255*259,dtype=np.float32).reshape(255,259)
        b = a.copy()
        b[1,17],b[-1,-1],b[19,75] = 99,109,30
        dirty = list(_dirty(a,b))
        self.assertEqual([(y,x,t.shape) for y,x,t in dirty],[(0,0,(64,128)),(192,256,(63,3))])
        for y,x,t in dirty:
            h,w = t.shape
            a[y:y+h,x:x+w] = t
        self.assertFalse(list(_dirty(a,b)))

    def sample(self,n=256):
        x = np.linspace(-1,1,n)
        X,Y = np.meshgrid(x,x)
        values = np.asarray(40.+30.*X-11.*Y,dtype=np.float32)
        mask = (X+.55)**2+(Y-.35)**2<.018
        return dict(x=x,y=x,values=values,mask=mask)

    def config(self,data):
        return dict(animation=False,series=[dict(name="a",type="scalarField",data=data,
                colorScale=dict(min=0,max=80))],xAxis=dict(type="value",min=-1,max=1),
                yAxis=dict(type="value",min=-1,max=1))

    def verify(self,w):
        QTest.qWait(85)
        live = w.grab().toImage()
        ref = w.export_image()
        def rgba(src):
            f = src.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(f.constBits(),np.uint8).reshape(f.height(),f.width(),4).astype("i")
        self.assertFalse(live.isNull())
        self.assertEqual(live.size(),ref.size())
        c,scale = w.primary_coord(),live.devicePixelRatio()
        crop = c.plot.adjusted(6,6,-6,-6)
        y0,x0 = round(crop.top()*scale),round(crop.left()*scale)
        y1,x1 = round(crop.bottom()*scale),round(crop.right()*scale)
        a,b = [rgba(m)[y0:y1,x0:x1] for m in (live,ref)]
        d = abs(a-b).max(axis=2)
        self.assertGreater(a[:,:,:3].std(),10.)
        self.assertLess((d>16).mean(),.003)
        self.assertLess(d.mean(),1.7)
        self.assertIsNone(w.probe(-.55,.35))
        return a

    def test_sampling(self):
        grid = self.sample()
        w = self.view(self.config(grid))
        w.resize(678,450)
        w.show()
        before = self.verify(w)
        self.assertTrue(w.patch_series_data(0,dict(blocks=[dict(start=(128,64),
                        values=np.full((64,64),75.,np.float32))]),base_revision=0,revision=1))
        after = self.verify(w)
        self.assertGreater(abs(after-before).mean(),1.)
        self.assertEqual(w.probe(-.14,.09)["value"],75.)
        p = getattr(w._viewport,"field_passes",None)
        if p:
            self.assertIsNone(p.error)
            self.assertEqual(p.last,dict(values=16384,mask=0,table=0,regions=1,draws=1))
            self.assertIsNone(p.layers[0].frame._image)
            self.assertEqual(p.stats["values"],256*256*4+16384)
        w.set_view_range(-.85,.7)
        self.verify(w)
        if p:
            self.assertEqual(p.last["regions"],0)
        w.resize(720,492)
        QTest.qWait(280)
        self.verify(w)
        if p:
            self.assertEqual(p.last["regions"],0)
            self.assertEqual(p.layers[0].output.pixelSize(),p.layers[0].frame.size)
        w.set_option(dict(series=[],animation=False))
        QTest.qWait(80)
        if p:
            self.assertFalse(p.layers)

    def test_peers(self):
        from PySide6.QtWidgets import QWidget
        tm = ThemeManager.instance()
        self.addCleanup(tm.set_mode,tm.mode)
        hosts = [QWidget() for _ in range(2)]
        for host in hosts:
            self.addCleanup(host.close)
            host.setAttribute(Qt.WA_ShowWithoutActivating)
            host.resize(1030,420)
        a,b = [self.view(self.config(self.sample(n))) for n in (128,192)]
        for i,view in enumerate([a,b]):
            view.setParent(hosts[0])
            view.setGeometry(510*i,0,504,388)
        hosts[0].show()
        self.verify(a)
        self.verify(b)
        first = getattr(a._viewport,"field_passes",None)
        second = getattr(b._viewport,"field_passes",None)
        if first:
            self.assertIsNone(first.error)
            self.assertIsNone(second.error)
            self.assertIsNot(first.layers[0].output,second.layers[0].output)
        tm.toggle()
        for view in [a,b]:
            self.verify(view)
        a.setParent(hosts[1])
        a.show()
        hosts[1].show()
        QTest.qWait(290)
        self.verify(a)
        self.verify(b)
        if first:
            self.assertIsNone(first.error)
            self.assertIsNone(second.error)
        a.set_option(dict(series=[],animation=False))
        QTest.qWait(80)
        if first:
            self.assertFalse(first.layers)
            self.assertTrue(second.layers)
        self.verify(b)

    def test_reverse_and_transfer(self):
        data = self.sample()
        reverse = {k:(v[::-1,::-1] if v.ndim==2 else v[::-1]) for k,v in data.items()}
        w = self.view(self.config(data))
        w.resize(660,450)
        w.show()
        self.verify(w)
        for options in [dict(renormalize=True,opacity=.45),dict(interpolation="nearest"),
                dict(colorScale=dict(type="log",min=3.,max=40.,over=T("color.danger"))),
                dict(colorScale=dict(type="diverging",min=-20.,max=80.,missingColor=T("color.warning")))]:
            opt = self.config(reverse)
            opt["series"][0].update(options)
            w.set_option(opt)
            self.verify(w)
            p = getattr(w._viewport,"field_passes",None)
            if p:
                self.assertIsNone(p.error)
                self.assertEqual(p.last["values"]+p.last["mask"],0)
                self.assertEqual(p.stats["values"],256**2*4)
        if p:
            self.assertEqual(p.last["table"],4096)


if __name__ == "__main__":
    unittest.main(verbosity=2)
