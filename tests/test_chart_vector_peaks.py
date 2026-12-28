# -*- coding: utf-8 -*-
"""密集规则场与按原始行号完整排序的参照结果一致，量程验证不遮住异常。"""

from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts import vector_layout
from InstructionX_UIKit.charts.series_field import VectorField
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def layer(xlim, ylim, basis):
    bounds = SimpleNamespace(plot=QRectF(13.5, 14., 503., 378.),
                             x_axis=SimpleNamespace(vmin=xlim[0], vmax=xlim[1]),
                             y_axis=SimpleNamespace(vmin=ylim[0], vmax=ylim[1]))
    return SimpleNamespace(_coord=bounds, _basis=basis)


class Dense(unittest.TestCase):
    def verify(self, source, view):
        v = vector_layout.Vectors(view, source, 44.)
        field, c = v.field, view._coord
        u, d = vector_layout.components(field, view._basis)
        p = c.plot
        xx, yy = field.world(field.x, field.y[:, None])
        px = p.left() + (xx-c.x_axis.vmin)*v.sx
        py = p.bottom() + (yy-c.y_axis.vmin)*v.sy
        j, i = np.nonzero(field.valid & (px >= p.left()) & (px <= p.right()) &
                          (py >= p.top()) & (py <= p.bottom()))
        cell = np.floor((px[j, i]-p.left())/44.) + 12*np.floor((py[j, i]-p.top())/44.)
        a, b = field.source(i, j)
        ids = b*len(field.x) + a
        speed = np.hypot(u, d)
        order = np.lexsort((ids, -speed[j, i], cell))
        win = order[np.r_[True, np.diff(cell[order]) != 0]] if len(order) else order
        np.testing.assert_array_equal(v.ids, ids[win])
        np.testing.assert_array_equal(v.speed, speed)
        np.testing.assert_array_equal(v.amplitude, speed[j, i][win])
        np.testing.assert_array_equal(v.velocity, np.column_stack((u[j, i]*v.sx, d[j, i]*v.sy))[win])
        np.testing.assert_array_equal(v.center, np.column_stack((px[j, i], py[j, i]))[win])

    def test_dense(self):
        rng = np.random.default_rng(176)
        y, x = np.linspace(-1., 1., 152), np.linspace(-1., 1., 209)**3
        data = rng.integers(-3, 3, (len(y), len(x), 2)).astype(np.float32)
        data[24:67, :, 1] = np.nan
        data[70:93, 33:78] = 0.
        data[100:, :, 0] = rng.random((len(y)-100, len(x)))
        mask = rng.random(data.shape[:2]) < .16
        with patch.object(vector_layout, "strongest", side_effect=AssertionError):
            for a, b in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                for basis in ("world", "grid"):
                    src = dict(x=x[::a], y=y[::b], values=data, mask=mask, basis=basis,
                               direction=[[b, 0.], [0., a]])
                    for xs, ys in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                        self.verify(src, layer((-.8, .9)[::xs], (-.76, .92)[::ys], basis))

    def test_empty_and_ties(self):
        for value in (np.nan, 1., 0.):
            source = dict(values=np.full((157, 218, 2), value), y=np.arange(157)[::-1])
            for xlim in ((0., 217.), (500., 600.), (11.1, 11.9)):
                self.verify(source, layer(xlim, (156., 0.), None))

    def test_fixed_scale(self):
        data = dict(values=np.ones((128, 120, 2), np.float32))
        opt = dict(type="vectorField", data=data, colorScale=dict(min=0., max=2.))
        option = dict(series=[opt])
        with patch.object(np, "hypot", side_effect=AssertionError):
            VectorField.validate(opt, option)
            for scale in (dict(min=50., max=1.), dict(min=0., max=1., type="log"),
                          dict(min=0., max=1., colors=["无效颜色"])):
                opt["colorScale"] = scale
                with self.assertRaises(ValueError):
                    VectorField.validate(opt, option)
            data["mask"] = np.ones((120, 128), bool)
            with self.assertRaisesRegex(ValueError, "mask"):
                VectorField.validate(opt, option)
        data.pop("mask")
        opt["colorScale"] = dict(min=3.)
        with self.assertRaisesRegex(ValueError, "量程"):
            VectorField.validate(opt, option)


if __name__ == "__main__":
    unittest.main(verbosity=2)
