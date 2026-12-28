# -*- coding: utf-8 -*-
"""连续体修订共享一次复制，保留逐批重叠检查、回滚和跨帧覆盖顺序。"""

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

from PySide6.QtCore import QEventLoop, QTimer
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


    def commit(self, w, packets, ok=True):
        q = w.data_channel(0,mode="patch",first_sequence=1)
        loop = QEventLoop()
        timer = QTimer(loop)
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(6000)
        q.applied.connect(loop.quit)
        q.resync_requested.connect(loop.quit)
        base = w.data_status()["revisions"].get(0,0)
        for i,group in enumerate(packets,1):
            msg = dict(base_revision=base+i-1,revision=base+i,patch=dict(blocks=group))
            self.assertTrue(q.post(msg,sequence=i))
        loop.exec()
        self.assertEqual(q.status()["commits"],int(ok),q.status())
        self.assertEqual(q.status()["resync"],not ok)
        q.close()

    def test_repeated_regions(self):
        for size in (16,128):
            vol = np.zeros((size,)*3, np.uint16)
            w = self.view(t.single("isosurface3D",dict(values=vol),threshold=.5,blockSize=12))
            before = w._objects[0].meta["volume"]
            def piece(offset,value):
                return dict(start=[offset]*3,values=np.full((2,)*3,value,np.uint16))
            self.commit(w,[[piece(4,1)],[piece(6,2)],[piece(4,3)]])
            current = w._objects[0].meta
            self.assertIs(current["volume"]._base,before._version)
            self.assertEqual(len(current["volume"]._spans),2)
            self.assertFalse(current["volume"].values.flags.writeable)
            self.assertFalse(before.values.any())
            self.assertEqual(current["rebuilt"],1)
            self.assertEqual(w.data_status()["revisions"][0],3)
            vol[4:6,4:6,4:6] = 3
            vol[6:8,6:8,6:8] = 2
            np.testing.assert_array_equal(current["volume"].values,vol)
            self.commit(w,[[piece(4,9)],[piece(6,7),piece(7,7)]],False)
            self.assertIs(w._objects[0].meta,current)
            np.testing.assert_array_equal(current["volume"].values,vol)
            self.commit(w,[[piece(6,4)],[piece(6,5)]])
            vol[6:8,6:8,6:8] = 5
            np.testing.assert_array_equal(w._objects[0].meta["volume"].values,vol)

    def test_mask(self):
        a = np.zeros((8,8,8), np.uint16)
        w = self.view(t.single("isosurface3D",dict(values=a,mask=a),threshold=.5))
        b = np.ones((2,2,2),np.uint16)
        self.commit(w,[[dict(start=[2]*3,values=b)], [dict(field="mask",start=[3]*3,values=b)]])
        volume = w._objects[0].meta["volume"]
        self.assertFalse(volume.full)
        self.assertEqual(volume.values.sum(),8)
        self.assertIsNone(volume._base)


if __name__ == "__main__":
    unittest.main(verbosity=2)
