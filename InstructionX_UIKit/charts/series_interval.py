# -*- coding: utf-8 -*-
"""区间系列。缺测切断连续段，带的上下边界始终引用相同的原始行。"""

from bisect import bisect_left
from math import isfinite
from numbers import Real

import numpy as np
from PySide6.QtCore import QPointF

from .extensions import Layer, builtin
from .frames import rows
from .primitives import Geometry, ink, path_of


def _triples(opt):
    data = rows(opt.get("data", []))
    for i, row in enumerate(data):
        if isinstance(row, dict):
            row = row.get("value", (row.get("x", i), row.get("low"), row.get("high")))
        if row is None:
            yield i, i, None, None
            continue
        if not isinstance(row, (tuple, list, np.ndarray)) or len(row) != 3:
            raise ValueError(f"data[{i}] 需要三列")
        x, low, high = row
        if not isinstance(x, (Real, str)) and x is not None:
            raise ValueError(f"data[{i}].x 不是数值或类目")
        try:
            low, high = (float(v) if v is not None else np.nan for v in (low, high))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"data[{i}] 界限必须为数值") from exc
        if not (isfinite(low) and isfinite(high)):
            low = high = None
        elif low > high:
            raise ValueError(f"data[{i}] 下界高于上界")
        yield i, x, low, high


def _paired(columns, indices, low, high):
    """同列首尾与上下界各自的两个极值取并集，保留原始顺序。"""
    if len(indices) < 3:
        return indices
    boundaries = np.flatnonzero(np.diff(columns)) + 1
    if len(boundaries) * 6 >= len(indices):
        return indices
    edges = [0, *boundaries.tolist(), len(indices)]
    chosen = []
    for a, b in zip(edges, edges[1:]):
        if b - a < 7:
            chosen.extend(indices[a:b])
            continue
        ids = indices[a:b]
        lo, hi = low[ids], high[ids]
        chosen.extend(ids[k] for k in sorted({0, len(ids) - 1, lo.argmin(), hi.argmin(),
                                             lo.argmax(), hi.argmax()}))
    return chosen


class _Intervals(Layer):
    @classmethod
    def validate(cls, opt, option):
        previous = None
        for i, x, low, high in _triples(opt):
            if not isinstance(x, Real) or not isfinite(x):
                continue
            if previous is not None and x < previous and not getattr(cls, "horizontal", False):
                raise ValueError(f"data[{i}].x 逆序")
            previous = x

    @staticmethod
    def bounds(opt):
        xs, ys = [], []
        for i, x, low, high in _triples(opt):
            if x is None or isinstance(x, Real) and not isfinite(x):
                continue
            xs.append(x if isinstance(x, Real) else i)
            if low is not None:
                ys.extend((low, high))
        if not xs:
            return []
        return [[min(xs), min(ys, default=None)], [max(xs), max(ys, default=None)]]


@builtin("rangeArea")
class RangeArea(_Intervals):
    """同一 x 的上下限组成一条带。支持单调数值和类目横轴。"""

    def build(self, geom):
        coord = self._coord
        self._rows = list(_triples(self.opt))
        self._x_keys, self._lookups, self._runs = [], [], []
        low, high = np.full(len(self._rows), np.nan), np.full(len(self._rows), np.nan)
        run = []
        scale = self.chart.devicePixelRatioF()
        self._pixels = {}

        def finish():
            if not run:
                return
            columns = [int(self._pixels[j][0] * scale) for j in run]
            self._runs.append(tuple(map(int, _paired(columns, run, low, high))))
            run.clear()

        for i, x, lo, hi in self._rows:
            if x is None or isinstance(x, Real) and not isfinite(x):
                finish()
                continue
            if isinstance(x, Real):
                self._x_keys.append(float(x))
                self._lookups.append(i)
            if lo is None:
                finish()
                continue
            low[i], high[i] = lo, hi
            p = coord.map_point(x, lo)
            self._pixels[i] = p.x(), p.y(), coord.map_point(x, hi).y()
            run.append(i)
        finish()
        self._draw(geom, 1.)

    def _draw(self, geom, t):
        area = self.opt.get("areaStyle") or {}
        fill = ink(area.get("color"), self.color(), area.get("opacity", .22))
        line = self.opt.get("lineStyle") or {}
        for run in self._runs:
            upper, lower = [], []
            for i in run:
                px, lo, hi = self._pixels[i]
                d = (lo - hi) * (1 - t) * .5
                upper.append(QPointF(px, hi + d))
                lower.append(QPointF(px, lo - d))
            if len(run) == 1:
                geom.line(upper + lower, self.color(), line.get("width", 1.5))
                continue
            geom.shape(path_of(upper + lower[::-1], True), fill)
            for points, name in ((upper, "upperLineStyle"), (lower, "lowerLineStyle")):
                style = {**line, **(self.opt.get(name) or {})}
                if style.get("show", True):
                    geom.polyline(points, style, self.color())

    def geometry(self, progress):
        if progress >= 1 or not hasattr(self, "_runs"):
            return self._geometry
        result = Geometry(self._geometry.plot)
        self._draw(result, progress)
        return result

    def _info(self, i):
        if i not in self._pixels:
            return None
        _, x, low, high = self._rows[i]
        px, bottom, top = self._pixels[i]
        return dict(series=self.name, dataIndex=i, index=i, value=(low, high), x=x,
                    low=low, high=high, pos=QPointF(px, (bottom + top) / 2))

    def value_at_index(self, index):
        return self._info(index + self._coord.x_axis.window_offset())

    def _nearest_value(self, coord, anchor):
        if not self._x_keys:
            return None
        j = bisect_left(self._x_keys, anchor)
        if j and (j == len(self._x_keys) or anchor - self._x_keys[j-1] <= self._x_keys[j] - anchor):
            j -= 1
        return self._info(self._lookups[j])

    def hit_test(self, pos):
        if not self._geometry.plot.contains(pos):
            return None
        x = self._coord.invert_x(pos)
        info = (self.value_at_index(x) if self._coord.x_axis.type == "category"
                else self._nearest_value(self._coord, x))
        if info is not None:
            i = info["index"]
            px, lo, hi = self._pixels[i]
            if abs(pos.x() - px) > 3:
                j = i + (1 if pos.x() > px else -1)
                if j not in self._pixels or self._pixels[j][0] == px:
                    return None
                end, lo2, hi2 = self._pixels[j]
                ratio = (pos.x() - px) / (end - px)
                if not 0 <= ratio <= 1:
                    return None
                lo += (lo2 - lo) * ratio
                hi += (hi2 - hi) * ratio
            if hi - 3 <= pos.y() <= lo + 3:
                return info
        return None
