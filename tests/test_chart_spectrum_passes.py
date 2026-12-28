# -*- coding: utf-8 -*-
"""时频环绕、间断、区间峰值与 GPU 更新范围。"""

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
from InstructionX_UIKit.charts.spectrum_rhi import ring_regions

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
        rng = np.random.default_rng(714)
        a = rng.integers(0,512,(257,27))
        src = a.copy()
        offset = 0
        for advance in (1,4,17,234,97,514,0):
            start = (offset+advance)%len(a)
            b = np.roll(a,-advance,axis=0)
            if advance:
                b[-advance:] = 0
            else:
                b[::2] = 2
            for y,x,block in ring_regions(a,b,offset,start):
                src[y:y+len(block)] = block
            np.testing.assert_array_equal(src,np.roll(b,start,axis=0))
            offset,a = start,b

    def test_native(self):
        freq = np.arange(32,dtype=np.float32)
        def rows(a,b):
            t = np.arange(a,b,dtype=np.float32)
            z = (t[:,None]+freq[None,:]*3)%16
            z[t%41==0,4:9] = np.nan
            z[t%33==0,14] = 35.
            return np.column_stack((t,z))
        def opt(a):
            return dict(animation=False,series=[dict(name="s",type="spectrogram",frequency=freq,
                colorScale=dict(min=0,max=35),timeStep=1,frequencyStep=1,capacity=211,data=a)])
        w = self.view(opt(rows(0,211)))
        w.show()
        QTest.qWait(170)
        manager = getattr(w._viewport,"field_passes",None)
        def pixels(img):
            q = img.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(q.constBits(),np.uint8).reshape(q.height(),q.width(),4).astype("i")
        def verify():
            QTest.qWait(95)
            if manager:
                self.assertIsNone(manager.error)
                self.assertIsNone(manager.layers[0].frame._image)
            live = w.grab().toImage()
            ref = w.export_image()
            rect,r = w.primary_coord().plot,live.devicePixelRatio()
            t,l = int(rect.top()*r)+8,int(rect.left()*r)+8
            b,h = int(rect.bottom()*r)-8,int(rect.right()*r)-8
            src,dst = [pixels(m)[t:b,l:h] for m in (live,ref)]
            delta = abs(src-dst).max(axis=-1)
            self.assertGreater(np.std(src[:,:,:3]),10)
            self.assertLess(delta.mean(),2.)
            self.assertLess(np.mean(delta>35),.01)
        verify()
        first = 211
        for seq,n in enumerate([4,204,8,25],1):
            self.assertTrue(w.append_series_data(0,rows(first,first+n),sequence=seq))
            first += n
            verify()
            if manager:
                self.assertEqual(manager.last["values"],n*32*4)
                self.assertEqual(manager.last["table"],0)
                self.assertEqual(manager.layers[0].offset,first%211)
        w.set_view_range(first-30.2,first-2.1)
        verify()
        w.resize(533,413)
        QTest.qWait(300)
        verify()
        d = np.vstack((rows(0,1573),rows(1900,2110)))
        w.set_option(opt(d))
        verify()
        self.assertIsNone(w.probe(1600,3))
        self.assertEqual(w.probe(33,14)["value"],35.)


if __name__ == "__main__":
    unittest.main(verbosity=2)
