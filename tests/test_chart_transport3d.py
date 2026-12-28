# -*- coding: utf-8 -*-
"""逐点 Rodrigues 参考与流管批量旋转和分段结果对照。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.three.flows import _runs, transport, unit
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Transport(unittest.TestCase):
    def test_path(self):
        rng = np.random.default_rng(731)
        paths = (np.cumsum(rng.normal(size=(1700,3)),axis=0),
                 np.array([[0,0,0],[1,0,0],[2,0,0],[1,0,0],[2,0,0],[2,1,0]],float),
                 np.array([[0,0,0],[0,1,0]],float))
        for path in paths:
            along,left,up = transport(path)
            p = unit(np.cross(along[0],np.eye(3)[np.argmin(abs(along[0]))]))
            reference = [p]
            for u,v in zip(along[:-1],along[1:]):
                cross = np.cross(u,v)
                cosine = np.clip(u@v,-1.,1.)
                if cosine>-1+1.e-10:
                    delta = np.cross(cross,p)
                    p = p+delta+np.cross(cross,delta)/(1+cosine)
                p = unit(p-v*(p@v))
                reference.append(p)
            np.testing.assert_allclose(left,reference,atol=1.e-11)
            np.testing.assert_allclose(np.cross(left,up),along,atol=1.e-12)

    def test_boundaries(self):
        rng = np.random.default_rng(341)
        for n in (0,1,2,5,12,450):
            points = rng.integers(0,2,size=(n,3))
            valid = rng.random(n)>.26
            offsets = sorted(set([0,n,*range(0,n,13)]))
            expected = [(i,i+1) for i in range(n-1) if i+1 not in offsets and valid[i] and valid[i+1]
                        and not np.array_equal(points[i],points[i+1])]
            observed = [(i,j) for run in _runs(points,valid,offsets) for i,j in zip(run,run[1:])]
            self.assertEqual(observed,expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
