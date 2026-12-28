# -*- coding: utf-8 -*-
"""在共用高度中折叠正负偏差，逐像素保留正峰和负峰，提示回到真实样本。"""

from math import isfinite
import numpy as np
from PySide6.QtCore import QPointF

from ..theme import T
from .extensions import Layer, builtin
from .primitives import ink, path_of


def _trend(opt):
    src = opt.get("data", [])
    if not len(src):
        return np.empty((0, 2))
    a = np.asarray(src, dtype=float)
    if a.ndim != 2 or a.shape[1] != 2:
        raise ValueError("需要 [time, value]")
    if not np.all(np.isfinite(a[:, 0])) or (np.diff(a[:, 0]) < 0).any():
        raise ValueError("time 需要单调不减")
    return a


@builtin("horizon")
class Horizon(Layer):
    @staticmethod
    def validate(opt, option):
        _trend(opt)
        n = opt.get("bands", 3)
        if not isinstance(n, int) or not 1 <= n <= 32:
            raise ValueError("bands 需要 1 至 32 的整数")
        width = opt.get("bandWidth", 1)
        if not isfinite(width) or width <= 0 or not isfinite(opt.get("baseline", 0.)):
            raise ValueError("bandWidth 必须为正数，baseline 必须有限")

    @staticmethod
    def bounds(opt):
        a = _trend(opt)
        return [[a[0, 0], 0], [a[-1, 0], 1.]] if len(a) else []

    def build(self, geom):
        a = self._samples = _trend(self.opt)
        self.peaks = []
        if not len(a):
            return
        baseline = self.opt.get("baseline", 0.)
        width = self.opt.get("bandWidth", 1.)
        levels = self.opt.get("bands", 3)
        c, p = self._coord, geom.plot
        values = a[:, 1]-baseline
        valid = np.isfinite(values)
        x = np.array([c.x_axis.map(t, p.left(), p.right()) for t in a[:, 0]])
        dpr = self.chart.devicePixelRatioF()
        scheme = (self.opt.get("positiveColor", T("color.primary")),
                  self.opt.get("negativeColor", T("color.danger")))
        bounds = np.flatnonzero(np.diff(np.r_[False, valid, False]))
        for first, end in bounds.reshape(-1, 2):
            start = max(first, x.searchsorted(p.left())-1)
            stop = min(end, x.searchsorted(p.right(), "right")+1)
            if start >= stop:
                continue
            ids = np.r_[start, start+np.flatnonzero(np.diff(np.floor(x[start:stop]*dpr)))+1]
            choices = []
            for i, j in zip(ids, np.r_[ids[1:], stop]):
                lo = i+int(values[i:j].argmin())
                hi = i+int(values[i:j].argmax())
                choices.extend(sorted({int(i), lo, hi, int(j-1)}))
                self.peaks.append((lo, hi))
            xs, ys = x[choices], values[choices]
            for layer in range(levels):
                for sign, color in zip((1, -1), scheme):
                    bars = np.clip(sign*ys/width-layer, 0., 1.)
                    if not bars.any():
                        continue
                    points = [QPointF(float(s), float(p.bottom()-h*p.height())) for s, h in zip(xs, bars)]
                    bottom = [QPointF(xs[-1], p.bottom()), QPointF(xs[0], p.bottom())]
                    opacity = .26+.68*(layer+1)/levels
                    if len(points) == 1:
                        geom.line([points[0], bottom[0]], ink(color, opacity=opacity), 1.)
                    else:
                        geom.shape(path_of(points+bottom, True), ink(color, opacity=opacity))

    def value_at_index(self, index):
        if not 0 <= index < len(self._samples):
            return None
        t, v = self._samples[index]
        if not isfinite(v):
            return None
        base = self.opt.get("baseline", 0.)
        level = int(np.ceil(abs(v-base)/self.opt.get("bandWidth", 1.)))
        count = self.opt.get("bands", 3)
        return dict(series=self.name, pos=self._coord.map_point(t, .5), dataIndex=int(index), value=float(v),
                    x=float(t), baseline=base, band=min(level, count), overflow=level > count,
                    deviation=float(v-base), unit=self.opt.get("unit", ""),
                    color=ink(self.opt.get("negativeColor" if v<base else "positiveColor"),
                              T("color.danger" if v<base else "color.primary")))

    def _nearest_value(self, coord, anchor):
        xs = self._samples[:, 0]
        if not len(xs):
            return None
        i = min(len(xs)-1, int(xs.searchsorted(anchor)))
        if i and abs(xs[i-1]-anchor) <= abs(xs[i]-anchor):
            i -= 1
        return self.value_at_index(i)

    def hit_test(self, pos):
        if self._geometry.plot.contains(pos):
            return self._nearest_value(self._coord, self._coord.invert_x(pos))
        return None

    @staticmethod
    def tooltip_value(hit):
        return f"{hit['value']:g} {hit['unit']}   Δ {hit['deviation']:+g}   × {hit['band']}"
