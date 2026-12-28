# -*- coding: utf-8 -*-
"""按可见屏幕重新分箱，点选返回桶与原行，矩形选择逐样本判定。"""

import math
import numpy as np
from PySide6.QtCore import QPointF

from ..theme import T
from .extensions import Layer, builtin
from .field_data import finite_array
from .intensity import Scale
from .primitives import ink
from .hex_cells import Cells, buckets, hex_grid
from .series_field import FieldLayer


def points(opt):
    array = opt.get("data")
    if array is None or not len(array):
        return np.empty((0, 3)), np.empty(0, int)
    a = finite_array(array, "data", 2, allow_missing=True)
    if a.shape[1] not in (2, 3):
        raise ValueError("需要 [x,y] 或 [x,y,weight]")
    if np.isfinite(a).all():
        keep = None
    else:
        keep = np.flatnonzero(np.isfinite(a).all(axis=1))
        a = a[keep]
    if a.shape[1] == 3 and a[:, 2].min(initial=0)<0:
        raise ValueError("weight 不能为负数")
    return a.astype(float,copy=False), keep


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
        if not len(a):
            return []
        x,y = a[:,0],a[:,1]
        return [[float(x.min()),float(y.min())],[float(x.max()),float(y.max())]]

    def build(self, geom):
        a, ids = points(self.opt)
        self.count = self.total = 0
        self._source = None
        if not len(a):
            return
        plot, c = geom.plot, self._coord
        x, y = a[:, 0], a[:, 1]
        mask = ((x >= c.x_axis.vmin) & (x <= c.x_axis.vmax)
                & (y >= c.y_axis.vmin) & (y <= c.y_axis.vmax))
        if not mask.all():
            on = np.flatnonzero(mask)
            if not len(on):
                return
            a = a[on]
            ids = on if ids is None else ids[on]

        def position(v, axis):
            lo, hi = axis.vmin, axis.vmax
            if getattr(axis, "logarithmic", False):
                return (np.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo))
            return (v - lo) / (hi - lo or 1)
        px = position(a[:,0], c.x_axis)*plot.width()
        py = (1.-position(a[:,1], c.y_axis))*plot.height()
        size = self.opt.get("radius", 12.)
        weights = a[:,2] if a.shape[1]==3 else None
        grouping = buckets(px,py,size,plot.width(),plot.height(),weights)
        self._hits = cells = Cells(self.name,plot,size,ids,grouping)
        totals = cells.totals
        self.count = len(a)
        self.total = float(totals.sum())
        px += plot.left()
        py += plot.top()
        self._source = (ids,a,px,py)
        # 分箱由投影决定。窗口和缩放变化后旧桶的密度范围不再有意义。
        signature = (plot.width(), plot.height(), size, c.x_axis.vmin, c.x_axis.vmax,
                     c.y_axis.vmin, c.y_axis.vmax)
        previous = self._domain if signature == getattr(self, "_domain_view", None) else None
        scale = Scale(self.opt, totals, np.ones(len(totals), bool), self.chart.palette(), previous)
        self._domain_view = signature
        self._domain = scale.domain
        style = self.opt.get("itemStyle") or {}
        stroke = ink(style.get("borderColor"), T("color.bg.elevated"))
        from . import tile_rhi
        width = float(style.get("borderWidth",.8))
        colors = scale.rgba(totals,True)
        if tile_rhi.native(self,len(cells)):
            tiles = tile_rhi.Tiles(cells.x,cells.y,size*math.sqrt(3)*.5,size,
                                   colors,stroke.getRgb(),width,-1.)
            tile_rhi.emit(self,geom,tiles)
        else:
            cells.draw(geom,colors,stroke,width)
        FieldLayer.color_bar(self, geom, scale)

    def hit_test(self,pos):
        if self._hits and self._geometry.plot.contains(pos):
            return self._hits.at(pos)

    def selected_in(self, rect):
        if self._source is None:
            return []
        ids, data, x, y = self._source
        chosen = np.flatnonzero((x >= rect.left()) & (x <= rect.right())
                                & (y >= rect.top()) & (y <= rect.bottom()))
        return [dict(series=self.name, dataIndex=int(i if ids is None else ids[i]), value=data[i, 1], x=data[i, 0],
                     weight=data[i, 2] if data.shape[1] == 3 else 1., pos=QPointF(x[i], y[i])) for i in chosen]

    @staticmethod
    def tooltip_value(hit):
        return f"n = {hit['count']}   Σ = {hit['weight']:g}"
