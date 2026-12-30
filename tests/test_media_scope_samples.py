# -*- coding: utf-8 -*-
"""分析区域选样必须独立于输入内存顺序，按整数映射到原片列。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import numpy as np
from InstructionX_UIKit.media import AnalysisKey, ScopeFrame, SignalRange


def key(bits=10, step=3):
    return AnalysisKey(("a", 1, "x", 8, 0), (83, 61), 0, 5, (4, 3, 73, 47), SignalRange(bits), step)


class Samples(unittest.TestCase):
    def test_nonuniform(self):
        for bits in (1, 8, 10, 16):
            for step in (1, 3, 9):
                k = key(bits, step)
                n, b = 2**bits, min(29, 2**bits)
                raw = np.random.default_rng(19).integers(0, n, size=(43, 37, 6), dtype=np.int32)
                vals = raw[::-1, ::-1, ::-1]
                args = dict(cb=vals[..., 1], cr=vals[..., 2], rgb=vals[..., 3:])
                for want_c, want_rgb in ((False, False), (True, True), (False, True), (True, False)):
                    opt = {param: arr for param, arr in args.items() if (want_rgb if param=="rgb" else want_c)}
                    result = ScopeFrame.from_planes(k, vals[..., 0], columns=31, bins=29, **opt)
                    self.assertEqual(result.proxy_size, (37, 43))
                    hist = np.zeros(n)
                    wave = np.zeros((b, 31))
                    vector = np.zeros((b, b))
                    rgb = np.zeros((3, b, 31))
                    # [4,77)×[3,50) 外扩覆盖到小图的 [1,35)×[2,36)。
                    for j in range(2, 36, step):
                        for i in range(1, 35, step):
                            column = (i-1)*31//34
                            data = vals[j,i]
                            hist[data[0]] += 1
                            y, cb, cr, *codes = data*b//n
                            wave[y,column] += 1
                            vector[cr,cb] += 1
                            for idx, code in enumerate(codes):
                                rgb[idx, code, column] += 1
                    np.testing.assert_array_equal(result.histogram, hist)
                    np.testing.assert_array_equal(result.waveform, wave)
                    np.testing.assert_array_equal(result.vectorscope, vector if want_c else None)
                    np.testing.assert_array_equal(result.rgb, rgb if want_rgb else None)

    def test_validation(self):
        a = np.zeros((100, 90), dtype=np.int32)
        a[0] = -2
        k = key(8,1)
        ScopeFrame.from_planes(k, a)
        for opts in (dict(columns=False), dict(bins=1.4), dict(rgb=a), dict(rgb=a[..., None]),
                     dict(cb=a), dict(cb=a, cr=a[:-1]), dict(rgb=np.zeros((100,90,4)))):
            with self.assertRaises(ValueError):
                ScopeFrame.from_planes(k, a, **opts)
        for value in (256, -1):
            a[50, 55] = value
            with self.assertRaises(ValueError):
                ScopeFrame.from_planes(k, a)


if __name__ == "__main__":
    unittest.main(verbosity=2)
