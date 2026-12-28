# -*- coding: utf-8 -*-
"""三维轨迹和散点编号保真、唯一性及缺失点映射。"""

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

    def test_large_integer(self):
        from InstructionX_UIKit.charts.three.geometry import point_ids
        for values in ([0,1,2**64-1], [2**64-1,2,0], [2,2**64-1,1]):
            x = np.array(values,dtype=np.uint64)
            self.assertIs(point_ids(x,3),x)
        self.assertEqual(point_ids([1,"1",2],3).tolist(),[1,"1",2])
        for ids in ([0,2,0],np.array([0,2,0]),np.array([2**64-2,0,2**64-2],np.uint64),
                    np.array([2.,np.inf,0.]), np.array([1.,2.,np.nan]), [1,None,3],
                    np.ones((3,1))):
            with self.assertRaises(ValueError):
                point_ids(ids,3)

    def test_indices(self):
        ids = np.arange(3,dtype=np.uint64)+2**63
        a = np.array([[0.,1,2],[1,2,3],[2,3,4]])
        w = self.view(t.single("scatter3D",dict(vertices=a,ids=ids),"点"))
        b = w._objects[0].batches[0]
        np.testing.assert_equal(b.ids,ids)
        a[1,1] = np.nan
        self.assertTrue(w.submit_frame({"点":dict(vertices=a,ids=ids)}, sequence=1, timestamp_ns=1))
        b = w._objects[0].batches[0]
        np.testing.assert_equal(b.ids,ids[[0,2]])
        np.testing.assert_equal(b.meta["rows"],[0,2])
        np.testing.assert_equal(b.vertices[:,0],a[[0,2]])
        np.testing.assert_equal(b.width,[7,7])


if __name__ == "__main__":
    unittest.main(verbosity=2)
