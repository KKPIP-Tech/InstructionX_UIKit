# -*- coding: utf-8 -*-
"""积分卷积数值方向、缺口切换和独立纹理覆盖。"""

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

    def test_convolution(self):
        x,y = np.meshgrid(np.linspace(1,-1,107),np.linspace(1,-1,66))
        uv = np.stack((.3-y,x+.1),axis=2)
        mask = np.zeros(x.shape,bool)
        mask[26:43,51:60] = True
        def option(v,config,**extra):
            return dict(animation=False,series=[dict(type="vectorField",length=24.,density=36.,
                         data=dict(x=x[0],y=y[:,0],values=v,**extra),lic=config,
                         colorScale=dict(min=.1,max=2.))],
                         xAxis=dict(min=-1,max=1,type="value"),yAxis=dict(min=-1,max=1,type="value"))
        config = dict(seed=91,radius=6,step=.75,kernel="hann")
        w = self.view(option(uv,config))
        w.show()
        QTest.qWait(190)
        m = getattr(w._viewport,"field_passes",None)
        def pixels(img):
            q = img.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(q.constBits(),np.uint8).reshape(q.height(),q.width(),4).astype("i")
        def crop(image):
            r,d = w.primary_coord().plot,image.devicePixelRatio()
            t,l = round(r.top()*d)+6,round(r.left()*d)+6
            b,h = round(r.bottom()*d)-6,round(r.right()*d)-6
            return pixels(image)[t:b,l:h]
        def verify(smooth=True,arrows=True):
            QTest.qWait(90)
            if m:
                self.assertIsNone(m.error)
                self.assertIsNone(m.layers[0,"lic"].frame._image)
                self.assertEqual(m.layers[0,"lic"].frame.filter_image,smooth)
                self.assertEqual(0 in m.layers,arrows)
            live = w.grab().toImage()
            base = w.export_image()
            q,v = crop(live),crop(base)
            delta = np.max(abs(q-v),axis=2)
            self.assertLess(delta.mean(),3.4)
            self.assertLess(np.mean(delta>48),.012)
            self.assertGreater(q.std(),15.)
            return q
        first = verify()
        w.set_option(option(uv,dict(config,kernel="box",arrows=False),mask=mask))
        verify(False,False)
        self.assertIsNone(w.probe(x[35,55],y[35,55]))
        w.set_option(option(uv,config))
        np.testing.assert_array_equal(first,verify())
        self.assertTrue(w.patch_series_data(0,dict(blocks=[dict(start=[44,94,0],
                          values=np.full((5,8,2),-1.))]),base_revision=0,revision=1))
        self.assertGreater(np.max(np.abs(first-verify())),25)
        if m:
            self.assertLess(m.last["values"],uv.shape[0]*uv.shape[1]*16)
        w.set_option(option(uv,config,licTexture=np.full(x.shape,.5)))
        QTest.qWait(120)
        if m:
            self.assertNotIn((0,"lic"),m.layers)
        self.assertGreater(np.mean(np.abs(first-crop(w.grab().toImage()))),4)

    def test_integer_grid(self):
        from InstructionX_UIKit.charts.lic import convolve
        z = np.ones((8,12,2),dtype=np.int32)
        self.assertTrue(np.isfinite(convolve(dict(values=z,basis="grid"))).all())


if __name__ == "__main__":
    unittest.main(verbosity=2)
