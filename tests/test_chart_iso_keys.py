# -*- coding: utf-8 -*-
"""大索引、反向跨步和连续体场共用边界。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.three import iso_edges
from InstructionX_UIKit.charts.three.volume_data import Volume

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class EdgeTable(unittest.TestCase):
    def test_codes(self):
        rng = np.random.default_rng(43)
        for size in (71, 25010, 240123):
            for upper in (25000,2**32,2**44):
                a = rng.integers(0,upper,size,dtype=np.intp)
                a[::3] = 52
                a[-1] = upper-1
                ids,mapping = iso_edges._distinct(a)
                np.testing.assert_array_equal(np.unique(a),ids)
                np.testing.assert_array_equal(ids[mapping],a)

    def test_strided(self):
        from InstructionX_UIKit.charts.three.isosurfaces import _geometry
        rng = np.random.default_rng(59)
        data = rng.integers(0,4096,(15,17,16),dtype=np.uint16)[:,::-1,::2]
        mask = rng.uniform(size=data.shape)<.1
        for sign in ("above","below"):
            args = ({"inside":sign,"blockSize":8}, [1234.5], {})
            v = Volume(dict(values=data,mask=mask))
            a = _geometry(v,*args)[1]
            b = _geometry(Volume(dict(values=data.copy(),mask=mask)),*args)[1]
            c = _geometry(v,*args,shared=False)[1]
            for p,q,r in zip(a,b,c):
                np.testing.assert_array_equal(p,q)
                np.testing.assert_array_equal(p,r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
