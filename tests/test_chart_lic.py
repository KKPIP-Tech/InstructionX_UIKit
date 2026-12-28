# -*- coding: utf-8 -*-
"""卷积方向、噪声重放、局部更新和外部纹理。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.field_data import Field
from InstructionX_UIKit.charts import templates as t
from InstructionX_UIKit.charts.lic import convolve, Convolution
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def chart(self, kind, data, *, options=None, **style):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(dict(animation=False, series=[dict(type=kind, data=data, **style)], **(options or {})))
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_kernel(self):
        v = np.zeros((32,48,2))
        v[...,0] = 1
        a = convolve(v, seed=12, radius=5, kernel="box", step=1)
        b = convolve(-v, seed=12, radius=5, kernel="box", step=1)
        np.testing.assert_allclose(a,b)
        np.testing.assert_allclose(a[0,15], np.random.default_rng(12).random((32,48))[0,10:21].mean())
        self.assertLess(np.abs(np.diff(a,axis=1)).mean(),np.abs(np.diff(a,axis=0)).mean())
        mask = np.zeros(v.shape[:2], bool)
        mask[:,14] = True
        c = convolve(dict(values=v,mask=mask), seed=12,radius=5,kernel="box",step=1)
        self.assertTrue(np.isnan(c[:,14]).all())
        np.testing.assert_allclose(c[0,15],np.random.default_rng(12).random((32,48))[0,15:21].mean())

    def test_patch(self):
        uv = np.ones((41,42,2))
        config = dict(seed=14, radius=3)
        cache = Convolution()
        cache.update(Field.read(uv,2),"grid",config)
        uv[20,20] = [-1,2]
        a = cache.update(Field.read(uv,2),"grid",config)
        self.assertEqual(cache.dirty,(15,15,26,26))
        np.testing.assert_allclose(a,convolve(uv,**config))
        opts = t.lic(dict(values=uv, licTexture=a),arrows=False)["series"][0]
        v = self.chart("vectorField", opts.pop("data"), lic=opts["lic"])
        self.assertFalse(v.series_renderers[0]._arrows)
        self.assertEqual(v.probe(20,20)["value"], [-1,2])
        with self.assertRaises(ValueError):
            self.chart("vectorField", dict(values=uv, licTexture=a[:4]),lic=config)


if __name__ == "__main__":
    unittest.main(verbosity=2)
