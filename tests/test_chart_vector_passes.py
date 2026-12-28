# -*- coding: utf-8 -*-
"""矢量场实例缓冲、增量、方向、零值、透明度与窗口重建。"""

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
import numpy as np
from InstructionX_UIKit.charts.vector_rhi import ranges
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

    def test_changes(self):
        a = np.zeros((720,5),np.float32)
        b = a.copy()
        b.view(np.uint32)[[8,9,39,719],4] = 0xFFFFFFFF
        self.assertEqual(list(ranges(a,b)),[[8,10],[39,40],[719,720]])
        self.assertEqual(list(ranges(b,b.copy())),[])
        self.assertEqual(list(ranges(b,b[:400].copy())),[])
        self.assertEqual(list(ranges(b[:400],b)),[(0,720)])
        b[::4,1] = 1
        self.assertEqual(list(ranges(a,b)),[(0,720)])

    def image(self,w):
        QTest.qWait(90)
        def rgba(src):
            f = src.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(f.constBits(),np.uint8).reshape(f.height(),f.width(),4).astype('i')
        live = w.grab().toImage()
        reference = w.export_image()
        self.assertFalse(live.isNull())
        self.assertEqual(live.size(),reference.size())
        p,scale = w.primary_coord().plot,live.devicePixelRatio()
        y0,x0 = int(p.top()*scale)+4,int(p.left()*scale)+4
        y1,x1 = int(p.bottom()*scale)-4,int(p.right()*scale)-4
        a,b = (rgba(im)[y0:y1,x0:x1] for im in (live,reference))
        d = np.max(abs(a-b),axis=2)
        self.assertLess(d.mean(),2.5)
        self.assertLess(np.mean(d>90),.004)
        return a

    def test_draw(self):
        x,y = np.meshgrid(np.linspace(-1.,1.,128),np.linspace(-1.,1.,72))
        data = dict(x=x[0],y=y[:,0],values=np.stack((-y,x),axis=-1))
        data["values"][10:27,:40] = 0.
        base = dict(type="vectorField",data=data,density=26.,length=24.,equalLength=True,
                    colorScale=dict(min=0.,max=1.6))
        w = self.view(dict(animation=False,series=[base]))
        w.show()
        QTest.qWait(230)
        m = getattr(w._viewport,"field_passes",None)
        old = self.image(w)
        self.assertGreater(np.std(old[:,:,:3]),12.)
        if m:
            self.assertIsNone(m.error)
            layer = m.layers[0]
            count = len(w._series[0]._arrows.ids)
            self.assertEqual(m.stats["instance_bytes"],count*20)
            self.assertIsNone(layer.frame._image)
            previous = layer.instances
        delta = np.zeros((7,8,2))
        self.assertTrue(w.patch_series_data(0,dict(blocks=[dict(start=[32,57,0],values=delta)]),
                                              base_revision=0,revision=1))
        new = self.image(w)
        self.assertGreater(abs(new-old).max(),50)
        if m:
            self.assertIsNone(m.error)
            self.assertIs(previous,m.layers[0].instances)
            self.assertLess(m.last["instance_bytes"],count*20)
            self.assertLessEqual(m.last["instance_regions"],32)
        for style in [dict(showHead=False,width=2.,opacity=.6),dict(equalLength=False,showZero=False),
                      dict(showHead=True,colorBy="series",width=3.)]:
            w.set_option(dict(animation=False,series=[dict(base,**style)]))
            self.image(w)
            if m:
                self.assertIsNone(m.error)
        w.set_view_range(-.72,.85)
        self.image(w)
        w.resize(840,450)
        QTest.qWait(300)
        self.image(w)
        if m:
            self.assertEqual(m.layers[0].output.pixelSize(),m.layers[0].frame.size)
        blank = dict(data,values=np.zeros_like(data["values"]))
        w.set_option(dict(animation=False,series=[dict(base,showZero=False,data=blank)]))
        self.image(w)
        if m:
            self.assertEqual(len(m.layers[0].old),0)
        w.set_option(dict(animation=False,series=[dict(type="scalarField",data=dict(data,values=x+y))]))
        self.image(w)
        if m:
            self.assertIsNone(m.error)
            self.assertFalse(hasattr(m.layers[0],"instances"))
        w.set_option(dict(animation=False,series=[]))
        QTest.qWait(80)
        if m:
            self.assertFalse(m.layers)


if __name__ == "__main__":
    unittest.main(verbosity=2)
