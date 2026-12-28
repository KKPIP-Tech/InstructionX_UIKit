# -*- coding: utf-8 -*-
"""体纹理邻块合并、边缘与未呈现中间修订的上传验证。"""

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
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three.field_gpu import _regions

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

    def test_boxes(self):
        old = np.zeros((67,91,82),np.uint16)
        for pattern in ({(1,1,1),(1,1,2),(1,2,1)}, {(0,0,0),(0,2,1),(2,2,2)},
                        set(np.ndindex(2,2,2)), set(np.ndindex(3,3,3))):
            new = old.copy()
            cost = 0
            for key in pattern:
                block = new[tuple(slice(32*k,32*k+32) for k in key)]
                block.flat[-1] = 1
                cost += block.nbytes
            for groups in (pattern,None):
                actual = old.copy()
                written = 0
                regions = list(_regions(old,new,dirty=groups))
                for k,j,i,block in regions:
                    a,b,c = block.shape
                    actual[k:k+a,j:j+b,i:i+c] = block
                    written += block.nbytes
                np.testing.assert_array_equal(actual,new)
                self.assertEqual(cost,written)
                self.assertLessEqual(len(regions),3)
        self.assertEqual(len(list(_regions(None,old,dirty=set()))),1)
        self.assertFalse(list(_regions(old,new,dirty=set())))

    @unittest.skipIf(APP.platformName() in ("offscreen","minimal"),"无原生设备")
    def test_coalesced(self):
        initial = dict(values=np.zeros((64,64,96),np.uint16))
        opt = t.single("slice3D",initial,name="s",planes=["k"],cursor=[40,32,7],
                       colorScale=dict(min=0,max=65535))
        w = self.view(opt)
        w.camera.align("+Z")
        w.show()
        QTest.qWait(180)
        before = w.export_image()
        start = w.diagnostics()["volumeBytes"]
        self.assertTrue(w.capabilities()["deviceActive"])
        for i, (x,v) in enumerate(((0,40234),(64,31221)),1):
            block = dict(start=[0,0,x],values=np.full((16,64,32),v,np.uint16))
            self.assertTrue(w.patch_series_data("s",dict(blocks=[block]),base_revision=i-1,revision=i))
        after = w.export_image()
        self.assertNotEqual(before,after)
        self.assertEqual(w.diagnostics()["volumeBytes"]-start,4*32**3*2)
        for x in (0,64):
            initial["values"][:16,:,x:x+32] = 40234 if x==0 else 31221
        self.assertTrue(w.set_series_data(0,initial,revision=3))
        self.assertEqual(after,w.export_image())
        self.assertEqual(w.diagnostics()["volumeBytes"]-start,4*32**3*2)
        self.assertTrue(w.patch_series_data(0,dict(blocks=[
            dict(start=[0,0,0],values=np.full((32,64,96),50000,np.uint16))]),
            base_revision=3,revision=4))
        self.assertNotEqual(after,w.export_image())
        self.assertEqual(w.diagnostics()["volumeBytes"]-start,10*32**3*2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
