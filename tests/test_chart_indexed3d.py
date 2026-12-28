# -*- coding: utf-8 -*-
"""曲面节点共享、软件按面访问和实窗索引绘制。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three import templates as t

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    @staticmethod
    def data(n=36):
        x = np.linspace(-1,1,n)
        z = .08*np.sin(x[np.newaxis,:]*2)*np.cos(x[:,np.newaxis]*1.7)
        return dict(x=x,y=x,Z=z)

    def test_layout(self):
        from InstructionX_UIKit.charts.three.buffers import pack, pack_indexed
        w = self.view(t.single("surface3D",self.data(),"面"))
        b = w._objects[0].batches[0]
        self.assertNotIn("vertices",vars(b))
        shifted = np.array([.2,3,-1])
        p,rgba,idx = pack_indexed(b,shifted)
        self.assertEqual(idx.dtype,np.uint32)
        ref,colors = pack(b,shifted)
        np.testing.assert_equal(p[idx].reshape(-1,3),ref)
        np.testing.assert_equal(rgba[idx].reshape(-1,4),colors)
        self.assertLess(p.nbytes+rgba.nbytes+idx.nbytes,(ref.nbytes+colors.nbytes)//2)
        self.assertAlmostEqual(w.item_at(w.project([0,0,0]))["value"],0,places=4)

    def test_unused(self):
        opt = t.single("mesh3D", dict(vertices=[[0,0,0],[0,1,0],[1,1,2],[1,0,2],[7,8,9]],
                       faces=[[0,1,2],[2,3,0]]))
        w = self.view(opt)
        b = w._objects[0].batches[0]
        np.testing.assert_equal(b.extent(),[[0,0,0],[1,1,2]])
        self.assertNotIn("vertices",vars(b))

    @unittest.skipIf(APP.platformName() in ("offscreen","minimal"),"无真实 QRhi 输出")
    def test_device(self):
        from PySide6.QtGui import QRhi
        from PySide6.QtTest import QTest
        from InstructionX_UIKit.charts.three.geometry import Batch
        d = self.data()
        w = self.view(t.single("surface3D",d,"面",showEdges=False))
        w.show()
        QTest.qWait(160)
        layer = w._surface
        frame = layer.grabFramebuffer()
        self.assertFalse(frame.isNull())
        self.assertIsNone(layer.error)
        indexed = layer.rhi().isFeatureSupported(QRhi.Feature.ElementIndexUint)
        record = layer._resources.batches[(0,0)]
        self.assertEqual(len(record.buffers),3 if indexed else 2)
        b = w._objects[0].batches[0]
        if indexed:
            self.assertNotIn("vertices",vars(b))
            self.assertNotIn("colors",vars(b))
        # 相同网格强制按面展开，比较最终像素和索引/普通批次来回切换的生命周期。
        simple = Batch("triangle",b.vertices,b.colors,b.ids,values=b.values,meta=b.meta)
        w._objects[0].batches[0] = simple
        self.assertEqual(layer.grabFramebuffer(),frame)
        self.assertEqual(len(record.buffers),2)
        w._objects[0].batches[0] = b
        self.assertEqual(layer.grabFramebuffer(),frame)
        if indexed:
            self.assertEqual(layer.stats["lastIndexBytes"],b.indices.size*4)
        self.assertTrue(w.submit_frame({"面":dict(d,Z=-d["Z"])},sequence=1,timestamp_ns=1))
        self.assertNotEqual(layer.grabFramebuffer(),frame)
        self.assertIsNone(layer.error)
        self.assertEqual(layer.stats["lastIndexBytes"],0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
