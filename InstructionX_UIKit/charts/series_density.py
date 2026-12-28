# -*- coding: utf-8 -*-
"""密度轮廓共用插值和分位线，宿主提供已经估计好的密度和统计量。"""

from collections.abc import Mapping
from math import isfinite

import numpy as np
from PySide6.QtCore import QPointF

from ..theme import T
from .axes import AxisModel
from .canvas_paths import array_painter_path
from .extensions import Layer, builtin
from .field_data import finite_array, ordered
from .frames import rows
from .primitives import ink, paint_fill, path_of


def _groups(opt):
    for i, row in enumerate(rows(opt.get("data", []))):
        if not isinstance(row, Mapping):
            raise ValueError(f"data[{i}] 需要密度记录")
        d = row.get("density", [])
        if not len(d):
            continue
        table = finite_array(d, f"data[{i}].density", 2)
        if table.shape[1] != 2 or len(table) < 2 or (table[:, 1] < 0).any():
            raise ValueError(f"data[{i}] 需要至少两个 [v,d]，密度不能为负")
        x = ordered(table[:, 0], "density.v")
        for v in [row.get("median"), *row.get("quantiles", ())]:
            if v is not None and (not isfinite(v) or v < x[0] or v > x[-1]):
                raise ValueError("分位数超出密度支撑区间")
        yield i, row, x, table[:, 1].astype(float,copy=False)


class Density(Layer):
    @classmethod
    def validate(cls, opt, option):
        list(_groups(opt))
        if opt.get('side', 'both') not in ('both', 'left', 'right'):
            raise ValueError('side 需要 both、left 或 right')
        for k in ("maxWidth", "overlap", "densityMax"):
            if k in opt and (not isfinite(opt[k]) or opt[k] <= 0):
                raise ValueError(f"{k} 必须为有限正数")

    @staticmethod
    def category_count(opt):
        return len(opt.get("data", []))

    def build(self, geom):
        entries = list(_groups(self.opt))
        self._shapes = []
        self._group_colors = {}
        p = geom.plot
        axis = self._coord.y_axis if self.horizontal else self._coord.x_axis
        length = p.height() if self.horizontal else p.width()
        n = self.category_count(self.opt)
        if not n:
            return
        step = axis.band_width(0., length) or length/n
        maximum = self.opt.get("densityMax", max((a.max() for *_, a in entries), default=1.)) or 1.
        for i, row, v, d in entries:
            peak = d.max()
            if peak <= 0:
                continue
            denom = peak if self.opt.get("equalWidth", False) else maximum
            a = p.top() if self.horizontal else p.left()
            mid = axis.map(i, a, a+length) if axis.type == "category" else a+(i+.5)*step
            if self.horizontal:
                mid += step*.4
                scale = self.opt.get("overlap", 1.15)*step/denom
            else:
                scale = min(self.opt.get("maxWidth", 120), step*.82)*.5/denom

            def point(value, density, sign):
                if self.horizontal:
                    return QPointF(self._coord.x_axis.map(value, p.left(), p.right()),
                                   mid-(density*scale if sign > 0 else 0.))
                if self.opt.get("side") == ("left" if sign > 0 else "right"):
                    sign = 0
                return QPointF(mid+sign*density*scale, self._coord.y_axis.map(value, p.bottom(), p.top()))

            value_axis = self._coord.x_axis if self.horizontal else self._coord.y_axis
            if type(value_axis) is AxisModel and value_axis.type=="value" and value_axis.vmax!=value_axis.vmin:
                start,end = (p.left(),p.right()) if self.horizontal else (p.bottom(),p.top())
                values = start+(end-start)*((v-value_axis.vmin)/(value_axis.vmax-value_axis.vmin))
                longitudinal = np.concatenate((values,values[::-1]))
                offset = d*scale
                if self.horizontal:
                    transverse = np.concatenate((mid-offset,np.full(len(v),mid)))
                    path = array_painter_path(longitudinal,transverse)
                else:
                    side = self.opt.get("side")
                    plus = np.full(len(v),mid) if side=="left" else mid+offset
                    minus = np.full(len(v),mid) if side=="right" else mid-offset[::-1]
                    path = array_painter_path(np.concatenate((plus,minus)),longitudinal)
                path.closeSubpath()
            else:
                top = [point(x, y, 1) for x, y in zip(v, d)]
                bottom = [point(x, y, -1) for x, y in zip(v[::-1], d[::-1])]
                path = path_of(top+bottom, True)
            palette = self.chart.palette()
            color = ink(row.get("color", self.opt.get("color")), palette[i % len(palette)])
            style = self.opt.get("lineStyle") or {}
            geom.shape(path, paint_fill(self.opt.get("areaStyle") or {}, color, .48),
                       ink(style.get("color"), color), style.get("width", 1.5))
            for j, x in enumerate([row.get("median"), *row.get("quantiles", ())]):
                if x is None:
                    continue
                y = np.interp(x, v, d)
                start, stop = point(x, y, 1), point(x, y, -1)
                geom.polyline([start, stop], {"width": 2. if not j else 1.,
                              **(self.opt.get("medianStyle") or {})}, ink(T("color.text.primary")))
            self._group_colors[i] = paint_fill(self.opt.get("areaStyle") or {}, color)
            self._shapes.append((path, i, row, v, d))

    def probe(self, x, y):
        pos = self._coord.map_point(x, y)
        return self.hit_test(pos)

    def hit_test(self, pos):
        if not self._geometry.plot.contains(pos):
            return None
        p = self._geometry.plot
        value = (self._coord.invert_x(pos) if self.horizontal
                 else self._coord.y_axis.invert(pos.y(), p.bottom(), p.top()))
        for shape, i, row, v, d in reversed(self._shapes):
            if shape.contains(pos):
                density = float(np.interp(value, v, d))
                peers = [{"index": j, "name": str(r.get("name", j)), "density": float(np.interp(value, a, b))}
                         for _, j, r, a, b in self._shapes if a[0] <= value <= a[-1]]
                return dict(series=self.name, dataIndex=i, value=value, density=density, pos=pos, color=self._group_colors[i],
                            id=row.get("id", i), group=row.get("name", ""), median=row.get("median"), peers=peers,
                            unit=self.opt.get("unit", ""))
        return None

    @staticmethod
    def tooltip_value(hit):
        return f"{hit['group']}   {hit['value']:.5g} {hit['unit']}   f = {hit['density']:.5g}"


@builtin("violin")
class Violin(Density):
    horizontal = False

    @staticmethod
    def bounds(opt):
        return [[i, x] for i, _, v, _ in _groups(opt) for x in (v[0], v[-1])]


@builtin("ridgeline")
class Ridgeline(Density):
    horizontal = True

    @staticmethod
    def bounds(opt):
        return [[i, x] for i, _, v, _ in _groups(opt) for x in (v[0], v[-1])]
