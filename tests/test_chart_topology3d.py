# -*- coding: utf-8 -*-
"""三角网格只复用相同拓扑，换点、换面、掩膜和绕序逐帧校验。"""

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

    def test_topology(self):
        p = np.array([[0,0,0],[1,0,0],[1,1,1],[0,1,0]],float)
        f = np.array([[0,1,2],[2,3,0]], np.uint32)
        data = dict(vertices=p,faces=f)
        w = self.view(t.single("mesh3D",data,"面"))
        initial = w._objects[0].meta["_topology"]
        self.assertFalse(initial.flags.writeable)
        self.assertFalse(np.shares_memory(f,initial))

        def send(seq, **values):
            return w.submit_frame({"面":{**data,**values}}, sequence=seq, timestamp_ns=seq)
        p[2,2] = 8
        self.assertTrue(send(1, mask=[0,1,0,0],ids=[11,27]))
        obj = w._objects[0]
        self.assertIs(obj.meta["_topology"],initial)
        np.testing.assert_equal(obj.batches[0].ids,[27])
        self.assertEqual(obj.batches[0].vertices[0,0,2],8)
        for settings in (dict(vertices=p[:3]), dict(vertices=p*0), dict(ids=[3,3]),
                         dict(values=[0,1]), dict(mask=[0,1])):
            with self.assertRaises(ValueError):
                send(2,**settings)
            self.assertIs(obj, w._objects[0])
        for face in ([0,2,1],[2,0,3],[0,0,3],[2,3,4]):
            f[1] = face
            with self.assertRaises(ValueError):
                send(2)
            self.assertIs(obj, w._objects[0])
        f[:] = [[0,1,3],[1,2,3]]
        self.assertTrue(send(2))
        np.testing.assert_equal(w._objects[0].meta["indices"],f)
        np.testing.assert_equal(initial,[[0,1,2],[2,3,0]])

    def test_large_indices(self):
        from InstructionX_UIKit.charts.triangles import _validate_topology
        for n in (100,2**21,2**31,2**32):
            a = np.array([[0,1,n-1],[n-1,2,0]],np.uint64)
            _validate_topology(a,n)
            with self.assertRaisesRegex(ValueError,"重复"):
                _validate_topology(np.vstack((a,a[0,::-1])),n)
            a[1] = a[1,::-1]
            with self.assertRaisesRegex(ValueError,"绕序"):
                _validate_topology(a,n)


if __name__ == "__main__":
    unittest.main(verbosity=2)
