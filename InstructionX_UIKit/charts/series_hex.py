# -*- coding: utf-8 -*-
"""按可见屏幕重新分箱，点选返回桶与原行，矩形选择逐样本判定。"""

import math
import numpy as np
from PySide6.QtCore import QPointF

from ..theme import T
from .extensions import Layer, builtin
from .field_data import finite_array
from .intensity import Scale
from .primitives import path_of, ink
from .series_field import FieldLayer


def points(opt):
    array = opt.get("data")
    if array is None or not len(array):
        return np.empty((0, 3)), np.empty(0, int)
    a = finite_array(array, "data", 2, allow_missing=True)
    if a.shape[1] not in (2, 3):
        raise ValueError("需要 [x,y] 或 [x,y,weight]")
    keep = np.flatnonzero(np.isfinite(a).all(axis=1))
    if a.shape[1] == 3 and (a[keep, 2] < 0).any():
        raise ValueError("weight 不能为负数")
    return a[keep].astype(float), keep


def hex_grid(x, y, radius):
    """轴坐标转立方坐标后对误差最大的分量施加约束，分界点使用统一取整。"""
    q = (math.sqrt(3)/3*x-y/3)/radius
    r = (2/3*y)/radius
    s = -q-r
    a, b, c = np.rint(q), np.rint(r), np.rint(s)
    dx, dy, dz = abs(a-q), abs(b-r), abs(c-s)
    left = (dx > dy) & (dx > dz)
    right = ~left & (dy > dz)
    a[left] = -b[left]-c[left]
    b[right] = -a[right]-c[right]
    return a.astype(np.int64), b.astype(np.int64)


@builtin("hexbin")
class Hexbin(Layer):
    supports_scale = True

    @staticmethod
    def validate(opt, option):
        from .core import default_palette
        points(opt)
        size = opt.get("radius", 12)
        if not math.isfinite(size) or size < 1:
            raise ValueError("六边形边长不能小于一个逻辑像素")
        Scale(opt, np.zeros(1), np.ones(1, bool), default_palette())

    @staticmethod
    def bounds(opt):
        a, _ = points(opt)
        return [a[:, :2].min(axis=0).tolist(), a[:, :2].max(axis=0).tolist()] if len(a) else []

    def build(self, geom):
        a, ids = points(self.opt)
        self.count = self.total = 0
        self._source = None
        if not len(a):
            return
        plot, c = geom.plot, self._coord
        x, y = a[:, 0], a[:, 1]
        on = np.flatnonzero((x >= c.x_axis.vmin) & (x <= c.x_axis.vmax)
                            & (y >= c.y_axis.vmin) & (y <= c.y_axis.vmax))
        if not len(on):
            return
        data = a[on]
        def position(v, axis):
            lo, hi = axis.vmin, axis.vmax
            if getattr(axis, "logarithmic", False):
                return (np.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo))
            return (v - lo) / (hi - lo or 1)
        px = position(x[on], c.x_axis)*plot.width()
        py = (1.-position(y[on], c.y_axis))*plot.height()
        size = self.opt.get("radius", 12.)
        q, r = hex_grid(px, py, size)
        order = np.lexsort((q, r))
        qa, ra = q[order], r[order]
        starts = np.r_[0, np.flatnonzero((qa[1:] != qa[:-1]) | (ra[1:] != ra[:-1]))+1]
        ends = np.r_[starts[1:], len(order)]
        counts = ends-starts
        weights = data[:, 2] if data.shape[1] == 3 else np.ones(len(on))
        totals = np.add.reduceat(weights[order], starts)
        self.count = len(on)
        self.total = float(totals.sum())
        visible = ids[on]
        ordered_ids = visible[order]
        self._source = (visible, data, px+plot.left(), py+plot.top())
        # 分箱由投影决定。窗口和缩放变化后旧桶的密度范围不再有意义。
        signature = (plot.width(), plot.height(), size, c.x_axis.vmin, c.x_axis.vmax,
                     c.y_axis.vmin, c.y_axis.vmax)
        previous = self._domain if signature == getattr(self, "_domain_view", None) else None
        scale = Scale(self.opt, totals, np.ones(len(totals), bool), self.chart.palette(), previous)
        self._domain_view = signature
        self._domain = scale.domain
        style = self.opt.get("itemStyle") or {}
        stroke = ink(style.get("borderColor"), T("color.bg.elevated"))
        offsets = [QPointF(size*math.sin(i*math.pi/3), size*math.cos(i*math.pi/3)) for i in range(6)]
        for start, end, count, value in zip(starts, ends, counts, totals):
            center = plot.topLeft()+QPointF(math.sqrt(3)*size*(qa[start]+ra[start]*.5), size*1.5*ra[start])
            path = path_of([center+delta for delta in offsets], True)
            geom.shape(path, scale.color(value), stroke, style.get("borderWidth", .8))
            indices = ordered_ids[start:end]
            self.hit(path, int(indices[0]), float(value), center, count=int(count), weight=float(value),
                     axial=(int(qa[start]), int(ra[start])), sourceIndices=indices,
                     rawValue=float(value))
        FieldLayer.color_bar(self, geom, scale)

    def selected_in(self, rect):
        if self._source is None:
            return []
        ids, data, x, y = self._source
        chosen = np.flatnonzero((x >= rect.left()) & (x <= rect.right())
                                & (y >= rect.top()) & (y <= rect.bottom()))
        return [dict(series=self.name, dataIndex=int(ids[i]), value=data[i, 1], x=data[i, 0],
                     weight=data[i, 2] if data.shape[1] == 3 else 1., pos=QPointF(x[i], y[i])) for i in chosen]

    @staticmethod
    def tooltip_value(hit):
        return f"n = {hit['count']}   Σ = {hit['weight']:g}"
