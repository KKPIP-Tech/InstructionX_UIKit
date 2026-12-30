# -*- coding: utf-8 -*-
"""检查网格线的编码、拾取和实际绘制像素。"""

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

    def test_streams(self):
        from InstructionX_UIKit.charts.three.buffers import pack, pack_grid
        from InstructionX_UIKit.charts.three.geometry import GridEdges
        matrix = np.arange(48,dtype=float).reshape(8,6)
        data = dict(Z=matrix,x=1.e7+np.arange(6)*.2)
        w = self.view(t.single("surface3D",data,"面",lineStyle={"type":"dashed","opacity":.35}))
        first = w._objects[0].batches[-1]
        self.assertIsInstance(first,GridEdges)
        origin = np.array([1.e7,0,20])
        a,b = pack_grid(first,origin)
        self.assertNotIn("vertices",vars(first))
        self.assertNotIn("colors",vars(first))
        expected = pack(first,origin)
        np.testing.assert_equal(a,expected[0])
        np.testing.assert_equal(b,expected[1])
        self.assertTrue(w.set_series_data(0,dict(data,Z=matrix+10)))
        second = w._objects[0].batches[-1]
        c,d = pack_grid(second,origin,first,b)
        self.assertIs(b,d)
        self.assertFalse(np.array_equal(a,c))
        for style in (dict(width=2.), dict(opacity=.57), dict(type="dotted")):
            w.update_series("面",{"lineStyle":style})
            current = w._objects[0].batches[-1]
            _,s = pack_grid(current,origin,second,b)
            self.assertIsNot(s,b)
            np.testing.assert_equal(s,pack(current,origin)[1])

    def test_visible_bounds(self):
        z = np.zeros((6,8))
        z[1,1],z[1,3] = 51,-19
        z[0] = np.nan
        for interval in (1,2,4):
            w = self.view(t.wireframe(dict(Z=z),interval=interval))
            b = w._objects[0].batches[0]
            box = b.extent()
            self.assertIs(box,b.extent())
            self.assertNotIn("vertices",vars(b))
            v = b.vertices.reshape(-1,3)
            np.testing.assert_equal(box,[v.min(axis=0),v.max(axis=0)])

    def test_mask_and_pick(self):
        z = np.arange(12,dtype=float).reshape(3,4)
        z[2,3] = np.nan
        w = self.view(t.wireframe(dict(Z=z),interval=1))
        b = w._objects[0].batches[0]
        self.assertTrue(np.isfinite(b.vertices).all())
        self.assertTrue(np.isfinite(b.values).all())
        self.assertEqual(len(b.ids),15)
        self.assertIsNotNone(w.item_at(w.project([.5,0.,.5])))
        self.assertFalse(w.export_image().isNull())
        w.update_series(0,{"showEdges":False,"wireframe":False})
        self.assertEqual([b.kind for b in w._objects[0].batches],["triangle"])

    @unittest.skipIf(APP.platformName() in ("offscreen","minimal"),"需要真实 QRhi 窗口")
    def test_device(self):
        from PySide6.QtTest import QTest
        from InstructionX_UIKit.charts.three.geometry import Batch
        z = np.sin(np.linspace(0,6,99)).reshape(9,11)
        w = self.view(t.single("surface3D",dict(Z=z),"网格",lineStyle=dict(type="dashed")))
        w.show()
        QTest.qWait(170)
        layer = w._surface
        a = layer.grabFramebuffer()
        record = layer._resources.batches[(0,1)]
        s = record.previous[1]
        self.assertTrue(w.set_series_data(0,dict(Z=z[::-1])))
        b = layer.grabFramebuffer()
        self.assertNotEqual(a,b)
        self.assertIs(s,record.previous[1])
        edges = w._objects[0].batches[1]
        self.assertNotIn("vertices",vars(edges))
        w._objects[0].batches[1] = Batch("line",edges.vertices,edges.colors,edges.ids,edges.width,
                                         edges.values,edges.meta)
        self.assertEqual(layer.grabFramebuffer(),b)
        self.assertIsNone(layer.error)


if __name__ == "__main__":
    unittest.main(verbosity=2)
