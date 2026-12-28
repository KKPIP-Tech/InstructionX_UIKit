# -*- coding: utf-8 -*-
"""设备实例差异按位重放，覆盖逐行属性、上传限额和缩短的缓冲区。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from InstructionX_UIKit.charts.vector_rhi import ranges


class Upload(unittest.TestCase):
    def test_bit_changes(self):
        a = np.zeros((129, 8), np.float32)
        b = a.copy()
        # 同为 NaN 的两个颜色载荷和负零必须按位比较。
        a.view(np.uint32)[0,4] = b.view(np.uint32)[0,4] = 0xFFCC8855
        b.view(np.uint32)[0,4] ^= 1
        b[1,7] = -0.
        b[128,0] = 16.
        self.assertEqual(list(ranges(a,b)), [[0,2],[128,129]])
        self.assertFalse(list(ranges(a,a.copy())))
        for i in range(8):
            changed = a.copy()
            changed.view(np.uint32)[i*3,i] ^= 0x10000000
            self.assertEqual(list(ranges(a, changed)), [[3*i,3*i+1]])

    def test_equivalent(self):
        rng = np.random.default_rng(760)
        for n, stride in ((128,5),(191,8),(60001,8),(773,6)):
            a = rng.integers(0,2**32,(n, stride), dtype=np.uint32)
            for rate in (0., .0001, .01, .3, 1.):
                b = a.copy()
                b[rng.random(b.shape)<rate] ^= 1
                for old, new in ((a,b), (a,b[3:]), (a[::-2],b[::-2]),
                                 (np.asfortranarray(a), np.asfortranarray(b))):
                    flags = np.any(new!=old[:len(new)], axis=1)
                    runs = np.flatnonzero(np.diff(flags,prepend=False,append=False)).reshape(-1,2)
                    expected = runs.tolist() if len(runs)<=32 else [[int(runs[0,0]),int(runs[-1,1])]]
                    found = [list(pair) for pair in ranges(old.view(np.float32),new.view(np.float32))]
                    self.assertEqual(found, expected)
                    copied = old.copy()
                    for start,end in found:
                        copied[start:end] = new[start:end]
                    np.testing.assert_array_equal(copied[:len(new)],new)
        self.assertEqual(list(ranges(None,b)), [(0,len(b))])
        self.assertEqual(list(ranges(a[:2],b)), [(0,len(b))])
        self.assertFalse(list(ranges(a,b[:0])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
