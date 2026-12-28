# -*- coding: utf-8 -*-
"""箭头方向、颜色、ID、边界和读数与展开几何一致。"""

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
from InstructionX_UIKit.charts.three.heads import Heads, CONE
from PySide6.QtTest import QTest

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

    def source(self):
        rng = np.random.default_rng(207)
        n = 1290
        return dict(P=rng.uniform(-1,1,(n,3)), U=rng.normal(size=(n,3)), ids=["s"+str(i) for i in range(n)])

    def test_expanded(self):
        src = self.source()
        w = self.view(t.single("vectorField3D",src,length=.45,reference=4.,anchor="center",
                               colorScale=dict(min=0,max=4)))
        h = w._objects[0].batches[-1]
        self.assertIsInstance(h,Heads)
        self.assertNotIn("vertices",vars(h))
        origin = np.array([1.,-2.,.3])
        positions,rgba = h.pack(origin)
        self.assertEqual(positions.nbytes+rgba.nbytes,len(src["P"])*64)
        p,axis,left,up = [v[:,None,None] for v in np.split(positions,4,axis=1)]
        corners = p-axis*CONE[...,2:3]+(left*CONE[...,0:1]+up*CONE[...,1:2])
        self.assertNotIn("vertices",vars(h))
        np.testing.assert_allclose(corners.reshape(-1,3,3)+origin,h.vertices,rtol=0,atol=1.e-6)
        np.testing.assert_allclose(h.extent(),[h.vertices.min((0,1)),h.vertices.max((0,1))],atol=1.e-12)
        short = {k:v[:200] for k,v in src.items()}
        w.set_series_data(0,short)
        plain = w._objects[0].batches[-1]
        n = len(plain.ids)
        np.testing.assert_allclose(h.vertices[:n],plain.vertices,atol=1.e-12)
        np.testing.assert_array_equal(h.colors[:n],plain.colors)
        np.testing.assert_array_equal(h.values[:n],plain.values)
        np.testing.assert_array_equal(h.ids[:n],plain.ids)
        np.testing.assert_array_equal(h.meta["rows"][:n],plain.meta["rows"])
        for key,value in plain.meta["attributes"].items():
            np.testing.assert_array_equal(h.meta["attributes"][key][:n],value)

    @unittest.skipIf(APP.platformName() in ("offscreen","minimal"),"需要原生窗口")
    def test_device(self):
        src = self.source()
        w = self.view(t.single("vectorField3D",src,length=.65,headRatio=.72,reference=4.))
        w.show()
        QTest.qWait(180)
        img = w.export_image()
        self.assertTrue(w.capabilities()["deviceActive"])
        h = w._objects[0].batches[-1]
        self.assertNotIn("vertices",vars(h))
        self.assertTrue(w.update_series(0,dict(showHead=False)))
        plain = w.export_image()
        self.assertNotEqual(img,plain)
        self.assertTrue(w.update_series(0,dict(showHead=True)))
        self.assertEqual(img,w.export_image())
        self.assertTrue(w.capabilities()["deviceActive"])
        self.assertLess(w.diagnostics()["lastGeometryBytes"],len(src["P"])*180)
        self.assertIsNotNone(w.item_at(w.project(h.tips[12])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
