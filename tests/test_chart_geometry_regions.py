# -*- coding: utf-8 -*-
"""大批次顶点变更和只读索引一致性。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.three.buffers import dirty, pack_indexed

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Blocks(unittest.TestCase):
    def test_columns(self):
        rng = np.random.default_rng(105)
        for dtype in (np.uint32,np.float32):
            for n in (3,4,6,10):
                a = np.zeros((32768,n),dtype=dtype)
                b = a.copy()
                if dtype==np.float32:
                    b[:,0] = -0.
                self.assertFalse(dirty(a,b))
                for count in (1,12,125,1600,32768):
                    idx = rng.choice(len(a),count,replace=False)
                    b[idx,rng.integers(0,n,count)] += 1
                    changes = np.any(a!=b,axis=1)
                    edges = np.flatnonzero(np.diff(changes,prepend=False,append=False))
                    if len(edges)>256:
                        edges = edges[[0,-1]]
                    expected = [tuple(v) for v in (edges*a.strides[0]).reshape(-1,2)]
                    self.assertEqual(dirty(a,b),expected)

    def test_indices(self):
        from types import SimpleNamespace
        idx = np.array([[0,1,2]])
        batch = SimpleNamespace(points=np.eye(3),indices=idx,rgba=np.ones((3,4)))
        original = pack_indexed(batch,0.)[2]
        self.assertIsNot(pack_indexed(batch,0.,batch,original)[2],original)
        idx.flags.writeable = False
        self.assertIs(pack_indexed(batch,0.,batch,original)[2],original)
        other = SimpleNamespace(**{**vars(batch),"indices":idx[:,::-1]})
        np.testing.assert_array_equal(pack_indexed(other,0.,batch,original)[2],idx[:,::-1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
