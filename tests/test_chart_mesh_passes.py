# -*- coding: utf-8 -*-
"""三角场数值插值、局部上传、单元和空洞的实窗对照。"""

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

    def test_mesh(self):
        data = dict(P=[[0,0],[1,0],[0,1],[1,1],[2,0],[2,1]],
                    F=[[0,1,2],[1,3,2],[1,4,3],[4,5,3]],values=np.array([0.,1.,2.,3.,4.,5.]))
        def opt(d,scale=None):
            return dict(animation=False,xAxis=dict(type="value",min=0,max=2),
                yAxis=dict(type="value",min=0,max=1),
                series=[dict(type="meshField",name="T",data=d,showEdges=False,
                    invalidColor=T("color.danger"),colorScale=scale or dict(min=0,max=5))])
        w = self.view(opt(data))
        w.show()
        QTest.qWait(180)
        manager = getattr(w._viewport,"field_passes",None)
        def pixels(img):
            q = img.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(q.constBits(),np.uint8).reshape(q.height(),q.width(),4).astype("i")
        def verify():
            QTest.qWait(90)
            if manager:
                self.assertIsNone(manager.error)
                self.assertIsNone(manager.layers[0].frame._image)
                self.assertGreaterEqual(manager.layers[0].capacity,12)
            live = w.grab().toImage()
            ref = w.export_image()
            rect,r = w.primary_coord().plot,live.devicePixelRatio()
            t,l = int(rect.top()*r)+6,int(rect.left()*r)+6
            b,h = int(rect.bottom()*r)-6,int(rect.right()*r)-6
            src,dst = [pixels(m)[t:b,l:h] for m in (live,ref)]
            delta = abs(src-dst).max(axis=-1)
            self.assertGreater(np.std(src[:,:,:3]),10)
            self.assertLess(delta.mean(),1.8)
            self.assertLess(np.mean(delta>25),.007)
            return src
        initial = verify()
        self.assertAlmostEqual(w.probe(.25,.25)["value"],.75)
        self.assertTrue(w.patch_series_data(0,dict(blocks=[dict(start=[3],values=[0.])]),
                            base_revision=0,revision=1))
        self.assertAlmostEqual(w.probe(.75,.75)["value"],.75)
        changed = verify()
        self.assertGreater(abs(initial-changed).mean(),8)
        if manager:
            self.assertEqual(manager.last["mesh_bytes"],3*16)
            self.assertEqual(manager.last["table"],0)
        cells = dict(data,location="cell",values=[0.,1.5,np.nan,4.])
        w.set_option(opt(cells))
        verify()
        self.assertFalse(w.probe(1.05,.15)["valid"])
        self.assertEqual(w.probe(1.85,.84)["value"],4.)
        w.set_option(opt(cells,dict(type="piecewise",levels=[1.,2.,4.3],min=0,max=5)))
        verify()
        if manager:
            self.assertEqual(manager.last.get("mesh_bytes",0),0)
        w.set_view_range(.2,1.77)
        verify()
        w.resize(612,482)
        QTest.qWait(280)
        verify()
        w.set_option(opt(dict(data,F=data["F"][:2])))
        verify()
        self.assertIsNone(w.probe(1.3,.5))


if __name__ == "__main__":
    unittest.main(verbosity=2)
