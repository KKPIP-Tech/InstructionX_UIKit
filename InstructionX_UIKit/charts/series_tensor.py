# -*- coding: utf-8 -*-
"""二维对称张量。椭圆按绝对大小编码，正负分量用各自主轴颜色区分。"""

import numpy as np
from PySide6.QtCore import QPointF

from .extensions import Layer, builtin
from .field_data import Field
from .frames import rows
from .primitives import ellipse, ink, path_of
from .series_field import _empty, _source
from .tensors import Axes, symmetric


def entries(data):
    if _empty(data):
        return None, np.empty(0, int), np.empty((0,2)), np.empty((0,2,2))
    if isinstance(data, dict) or isinstance(data, np.ndarray) and data.ndim == 3:
        f = Field.read(data, 3)
        j, i = np.nonzero(f.valid)
        x, y = f.world(f.x[i], f.y[j])
        u, v = f.source(i, j)
        matrices = symmetric(f.values[j, i], 2)
        basis = data.get("basis", "world") if isinstance(data, dict) else "world"
        if basis not in ("world", "grid"):
            raise ValueError("张量坐标基需要 world 或 grid")
        if basis == "grid":
            matrices = f.direction @ matrices @ f.direction.T
        return f, v*len(f.x)+u, np.column_stack((x, y)), matrices
    a = np.asarray(rows(data), float)
    if not a.size:
        return entries(None)
    if a.ndim != 2 or a.shape[1] != 5:
        raise ValueError("张量记录需要 [x,y,Txx,Txy,Tyy]")
    valid = np.isfinite(a).all(axis=1)
    return None, np.flatnonzero(valid), a[valid, :2], symmetric(a[valid, 2:], 2)


@builtin("tensorField")
class TensorField(Layer):
    components = 3

    @staticmethod
    def validate(opt, option):
        entries(_source(opt, option["series"]).get("data"))
        if not 0 <= opt.get("anisotropy", .025) <= 1:
            raise ValueError("anisotropy 需要 [0,1]")
        if opt.get("interpolation", "bilinear") not in ("bilinear", "nearest"):
            raise ValueError("插值方式需要 bilinear 或 nearest")
        if opt.get("glyph", "ellipse") not in ("axes", "ellipse"):
            raise ValueError("glyph 需要 axes 或 ellipse")
        for k in ("size", "scaleMax", "lineWidth"):
            if k in opt and (not np.isfinite(opt[k]) or opt[k] <= 0):
                raise ValueError(f"{k} 需要正数")

    @staticmethod
    def bounds(opt):
        f, _, xy, _ = entries(opt.get("data"))
        if f is not None:
            return f.bounds()
        return [xy.min(axis=0).tolist(), xy.max(axis=0).tolist()] if len(xy) else []

    def build(self, geom):
        source = _source(self.opt, self.chart._option["series"])
        self._field, ids, xy, m = entries(source.get("data"))
        self.axes = getattr(self, "axes", Axes()).update(ids, m, tolerance=self.opt.get("anisotropy", .025))
        self._points = xy
        if not len(ids):
            return
        palette = self.chart.palette()
        colors = (ink(self.opt.get("positiveColor"), palette[0]), ink(self.opt.get("negativeColor"), palette[1]))
        maximum = self.opt.get("scaleMax", np.abs(self.axes.values).max()) or 1.
        radius, width = self.opt.get("size", 28)/2, self.opt.get("lineWidth", 1.5)
        angle = np.arange(36)*np.pi/18
        circle = np.vstack((np.cos(angle), np.sin(angle)))
        c = self._coord
        for k, idx in enumerate(ids):
            x,y = xy[k]
            point = c.map_point(x, y)
            if not geom.plot.contains(point):
                continue
            vals = self.axes.values[k]
            lengths = np.clip(np.abs(vals)/maximum, 0., 1.)*radius
            primary = colors[int(vals[0] < 0)]
            axes = self.axes.directions[k]
            defined = self.axes.defined[k].all()
            size = max(1., lengths[0])
            if not defined:
                geom.dot(point, size, ink(primary, opacity=.18), primary, width)
            else:
                # 图符使用等比例屏幕单位，以免非正方形视口扭曲特征值之比。
                vec = axes * lengths
                vec[1] *= -1
                if self.opt.get("glyph", "ellipse") == "ellipse":
                    curve = [point+QPointF(dx, dy) for dx,dy in (vec @ circle).T]
                    geom.shape(path_of(curve, True), ink(primary, opacity=.2), primary, width)
                for value, (dx,dy) in zip(vals, vec.T):
                    geom.line([point-QPointF(dx,dy),point+QPointF(dx,dy)], colors[int(value<0)], width)
            raw = [float(x), float(y), *m[k][np.triu_indices(2)].tolist()]
            self.hit(ellipse(point, max(4., size)), int(idx), vals.tolist(), point, rawValue=raw,
                     eigenvalues=vals.tolist(), axes=axes.T.tolist() if defined else None, x=x, y=y,
                     degenerate=not defined, unit=self.opt.get("unit", self._field.unit if self._field else ""))

    def probe(self, x, y):
        if self._field is None:
            return self.hit_test(self._coord.map_point(x,y))
        data = self._field.probe(x,y, self.opt.get("interpolation", "bilinear"))
        if not data:
            return None
        m = symmetric([data["value"]], 2)
        src = _source(self.opt, self.chart._option["series"]).get("data")
        if isinstance(src, dict) and src.get("basis") == "grid":
            m = self._field.direction @ m @ self._field.direction.T
        a = Axes().update([0], m, tolerance=self.opt.get("anisotropy", .025))
        data.update(eigenvalues=a.values[0].tolist(), axes=a.directions[0].T.tolist() if a.defined[0].all()
                    else None, degenerate=not a.defined[0].all(), unit=self.opt.get("unit", data["unit"]))
        return data
