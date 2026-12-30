# -*- coding: utf-8 -*-
"""对照逐四面体参考，覆盖双向阈值、共享边、精确落点、缺测与局部修订。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.three.isosurfaces import _geometry
from InstructionX_UIKit.charts.three.volume_data import Volume
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def compare(data,level,sign,block=24):
    vol = Volume(data)
    options = {"inside":sign,"blockSize":block}
    levels = np.array([level])
    a = _geometry(vol,options,levels,{})[1]
    b = _geometry(vol,options,levels,{},shared=False)[1]
    if a is None or b is None:
        assert a is b
        return
    for x,y in zip(a,b):
        np.testing.assert_array_equal(x,y)


class Edges(unittest.TestCase):
    def test_all_signs(self):
        for sign in ("above","below"):
            for i in range(256):
                with self.subTest(sign=sign,code=i):
                    field = (i >> np.arange(8)) & 1
                    compare(field.reshape(2,2,2),.55,sign)

    def test_blocks(self):
        for n in (1,41):
            d = np.random.default_rng(n).normal(size=(12,15,17))
            d[1,2,2] = np.nan
            compare(d,.18,"above",7)
            compare(d.astype(np.float32),.18,"below",7)
            compare(d,d[6,7,7],"above",7)
            compare(dict(values=d,mask=np.indices(d.shape)[0]==5),0.,"above",5)

    def test_shared(self):
        from demo.chart_lab.atlas.volume import isosurface3D
        for t in np.linspace(0,56,7):
            data = isosurface3D(t)["series"][0]["data"]
            compare(data,.68,"below")
            vol = Volume(data)
            opt = dict(inside="below",blockSize=7)
            state,a = _geometry(vol,opt,[.68],{})
            self.assertTrue(state["meshKey"][5])
            d = dict(data,values=data["values"].copy())
            d["values"][7,7,7] = .353
            next_state,b = _geometry(Volume(d),opt,[.68],dict(state,volume=vol))
            self.assertEqual(next_state["rebuilt"],8)
            c = _geometry(Volume(d),opt,[.68],{},shared=False)[1]
            for first,second in zip(b,c):
                np.testing.assert_array_equal(first,second)


if __name__ == "__main__":
    unittest.main(verbosity=2)
