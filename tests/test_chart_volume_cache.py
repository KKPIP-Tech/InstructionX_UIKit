# -*- coding: utf-8 -*-
"""体修订槽复用、失败后恢复、旧视图存续与设备跳帧。"""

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

    def test_versions(self):
        src = np.zeros((128,128,128),np.uint16)
        w = self.view(t.single("slice3D", dict(values=src),name="v",colorScale=dict(min=0,max=65535)))
        rev = 0
        data = lambda: w._objects[0].meta["volume"].values
        volume = lambda: w._objects[0].meta["volume"]
        def step(offset,fail=False):
            nonlocal rev
            arr = np.full((8,3,6),rev+1,np.uint16)
            block = dict(start=(offset,5,5),values=arr)
            opt = dict(blocks=[block]*2 if fail else [block])
            self.assertTrue(w.patch_series_data(0,opt,base_revision=rev,revision=rev+1))
            src[offset:offset+8,5:8,5:11] = rev+1
            rev += 1
            arr[...] = 4000
            self.assertFalse(data().flags.writeable)
            np.testing.assert_array_equal(data(),src)
        step(0)
        first = data().ctypes.data
        step(20)
        second = data().ctypes.data
        self.assertNotEqual(first,second)
        step(50)
        self.assertEqual(data().ctypes.data, first)
        with self.assertRaises(ValueError):
            step(80,True)
        np.testing.assert_array_equal(data(),src)
        step(34)
        step(108)
        saved = data().ravel()[::9]
        before = saved.copy()
        for n in (90,91,3,13,16):
            step(n)
            self.assertLessEqual(len(volume()._pool.slots),2)
        np.testing.assert_array_equal(saved,before)
        exported = w.option()["series"][0]["data"]["values"]
        self.assertFalse(np.shares_memory(exported,data()))
        del saved
        for n in range(49,71,3):
            step(n)
        np.testing.assert_array_equal(exported[0],src[0])
        self.assertEqual(len(volume()._pool.slots),2)

    def test_ref_drop(self):
        src = np.zeros((128,)*3,np.uint16)
        w = self.view(t.single("slice3D",src,name="v",colorScale=dict(min=0,max=65535)))
        keep = []
        for i in range(1,6):
            delta = dict(blocks=[dict(start=[5,6,7],values=np.full((1,)*3,i,np.uint16))])
            self.assertTrue(w.patch_frame({"v":delta},base_revision=i-1,revision=i,sequence=i,timestamp_ns=i))
            keep.append(w._objects[0].meta["volume"].values.view())
        self.assertEqual([a[5,6,7] for a in keep],list(range(1,6)))
        self.assertTrue(w.set_series_data("v",src,revision=6))
        self.assertFalse(hasattr(w._objects[0].meta["volume"],"_pool"))
        self.assertFalse(np.any(w._objects[0].meta["volume"].values))

    @unittest.skipIf(APP.platformName() in ("offscreen","minimal"),"需要原生窗口")
    def test_gpu(self):
        src = np.zeros((128,)*3,np.uint16)
        w = self.view(t.single("slice3D",dict(values=src),name="v",planes=["k"],cursor=[63]*3,
                               colorScale=dict(min=0,max=65535)))
        w.camera.align("+Z")
        w.show()
        QTest.qWait(200)
        self.assertTrue(w.capabilities()["deviceActive"])
        img = w.export_image()
        for i in range(1,8):
            k = (i%4)*32
            a = np.full((10,32,32),i*7950,np.uint16)
            block = dict(start=[60,32,k],values=a)
            self.assertTrue(w.patch_series_data(0,dict(blocks=[block]),base_revision=i-1,revision=i))
            src[60:70,32:64,k:k+32] = a
            if i%3:
                fresh = w.export_image()
                self.assertNotEqual(img,fresh)
                img = fresh
        self.assertTrue(w.set_series_data(0,dict(values=src),revision=8))
        self.assertEqual(w.export_image(),img)
        self.assertTrue(w.capabilities()["deviceActive"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
