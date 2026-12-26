# -*- coding: utf-8 -*-
"""核对不可变高斯块、尺度方向、世界边界与全三阶球谐色基。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from dataclasses import replace
from math import sqrt

import numpy as np
from InstructionX_UIKit.spatial import GaussianBlock, GaussianPolicy
from InstructionX_UIKit.spatial.gaussian import sh_basis


def main():
    q = np.array([[0., 0., 1., 1.]])
    g = GaussianBlock.from_rgb("x", [[3, 2, 1]], [[3, 1, 2]], q, [.5], [[1, .3, 0]], origin=(1.e8, 0., 0.))
    q[0] = 0
    assert np.allclose(g.rotations, [[0, 0, sqrt(.5), sqrt(.5)]])
    assert np.allclose(g.covariance(0)[0], np.diag((1, 9, 4)), atol=2.e-6)
    assert np.allclose(np.array(g.bounds)-g.origin, [[-1, -10, -7], [7, 14, 9]], atol=2.e-6)
    assert np.allclose(g.colors((0, 0, 1)), [[1, .3, 0]]) and g.degree == 0
    for a in (g.centers, g.rotations, g.scales, g.opacity, g.sh):
        with np.testing.assert_raises(ValueError):
            a.flags.writeable = True
    for k, degree in enumerate((1, 4, 9, 16)):
        basis = sh_basis((1., .35, .3), k)
        assert len(basis) == degree and np.allclose(basis@basis, degree/(4*np.pi))
        sh = np.zeros((1, degree, 3))
        sh[0, -1, 0] = .1
        other = replace(g, sh=sh)
        assert other.degree == k
        assert np.isclose(other.colors((1., .35, .3))[0, 0], .5 + basis[-1]*.1)
    assert other.nbytes == 236
    for kw in (dict(centers=[[np.inf, 0, 0]]), dict(scales=[[0., 1., 1.]]), dict(rotations=q),
               dict(sh=np.ones((1, 12, 3))), dict(opacity=[1.5]), dict(origin=(0., np.nan, 0.))):
        with np.testing.assert_raises(ValueError):
            replace(g, **kw)
    for kw in (dict(record_limit=0), dict(min_alpha=0.), dict(support=9.), dict(min_variance=-1.)):
        with np.testing.assert_raises(ValueError):
            GaussianPolicy(**kw)
    print("[通过] 局部原点、椭球支撑范围、协方差、球谐方向与不可变属性")


if __name__ == "__main__":
    main()
