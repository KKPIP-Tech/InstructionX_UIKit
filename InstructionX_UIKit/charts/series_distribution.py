# -*- coding: utf-8 -*-
"""数值分箱和增减柱。真实边界、分母与累计值保留到交互层。"""

from bisect import bisect_right
from math import isfinite
from operator import itemgetter

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, builtin
from .field_data import finite_array, ordered
from .frames import rows
from .primitives import ink, paint_fill, rectangle


_LEFT = itemgetter(0)


def _sample_bins(samples, edges, sources=None):
    cuts = ordered(edges, "edges")
    if len(cuts) < 2:
        raise ValueError("至少需要两个分箱端点")
    data = finite_array(samples, "samples", 1, allow_missing=True)
    # 先排除越界与缺测，再按内部切点分配。最右端点因此也归入末箱。
    valid = np.flatnonzero((data >= cuts[0]) & (data <= cuts[-1]))
    labels = np.searchsorted(cuts[1:-1], data[valid], side="right")
    counts = np.bincount(labels, minlength=len(cuts)-1)
    if sources is not None:
        # 仅在交互几何中保存来源，箱内保持实际输入顺序，不按样本值重排。
        order = valid[np.argsort(labels, kind="stable")]
        sources.extend(np.split(order, np.cumsum(counts[:-1])))
    return [[float(a), float(b), int(n)] for a, b, n in zip(cuts, cuts[1:], counts)]


def histogram_bins(samples, edges):
    """按指定边界对样本分箱。末箱含右端，超出范围的样本不计数。"""
    return _sample_bins(samples, edges)


def _bins(opt, sources=None):
    mode = opt.get("binMode", "explicit")
    if mode not in ("explicit", "samples"):
        raise ValueError("未知分箱模式")
    data = rows(opt.get("data", []))
    if mode == "samples":
        data = _sample_bins(data, opt.get("edges", []), sources)
    if len(data) == 0:
        return []
    a = finite_array(data, "data", 2)
    if a.shape[1] != 3:
        raise ValueError("需要 [left, right, count]")
    low, high, count = a.astype(float, copy=False).T
    width = high-low
    if (width <= 0).any() or (count < 0).any() or (low[1:] < high[:-1]).any():
        raise ValueError("分箱宽度必须为正，不能重叠或含负计数")
    density = opt.get("density", False) or opt.get("scale") == "density"
    if not density and not np.allclose(width, width[0]):
        raise ValueError("不等宽分箱需要显式选择密度")
    total = count.sum()
    if density and not total:
        return []
    heights = count / (total*width) if density else count
    return list(zip(low.tolist(), high.tolist(), count.tolist(), heights.tolist()))


@builtin("histogram")
class Histogram(Layer):
    @classmethod
    def validate(cls, opt, option):
        _bins(opt)

    @staticmethod
    def bounds(opt):
        bins = _bins(opt)
        return [[bins[0][0], 0], [bins[-1][1], max(b[3] for b in bins)]] if bins else []

    def build(self, geom):
        sources = []
        self._bins = _bins(self.opt, sources)
        self._screen_bins = []
        self._direction = 1
        if not self._bins:
            return
        style = self.opt.get("itemStyle") or {}
        fill = paint_fill(style, self.color(), .86)
        edge = ink(style.get("borderColor"), T("color.bg.base"))
        width = style.get("borderWidth", 1)
        first = self._coord.map_point(self._bins[0][0], 0)
        last = self._coord.map_point(self._bins[-1][1], 0)
        direction = self._direction = -1 if last.x()<first.x() else 1
        for i, (lo, hi, count, height) in enumerate(self._bins):
            a, b = self._coord.map_point(lo, 0), self._coord.map_point(hi, height)
            rect = QRectF(a, b).normalized()
            item = rectangle(rect)
            geom.shape(item, fill, edge, width)
            self.hit(item, i, count, rect.center(), bounds=(lo, hi), left=lo, right=hi,
                     height=height, count=count, rightClosed=i == len(self._bins)-1)
            if sources:
                self._hits[-1][1].update(aggregated=True, sourceIndex=None,
                                         sourceIndices=sources[i].tolist(), rawValue=count)
            self._screen_bins.append((direction*a.x(), direction*b.x(), rect.top(), rect.bottom()))

    def _lookup(self, intervals, value):
        # 以原边界二分，相邻箱左闭右开，空隙不会并到两侧的箱体。
        i = bisect_right(intervals, value, key=_LEFT)-1
        if i < 0:
            return None
        end = intervals[i][1]
        if value < end or (i == len(intervals)-1 and value == end):
            return i
        return None

    def _axis_value_at(self, pos):
        if not self._hits:
            return None
        i = self._lookup(self._screen_bins, self._direction*pos.x())
        return dict(self._hits[i][1]) if i is not None else None

    def _nearest_value(self, coord, anchor):
        if not self._hits:
            return None
        i = self._lookup(self._bins, anchor)
        return dict(self._hits[i][1]) if i is not None else None

    def hit_test(self, pos):
        if not self._hits or not self._geometry.plot.contains(pos):
            return None
        # 用绘制时的同一对端点。坐标反算的浮点误差会把公共边界送回前一箱。
        i = self._lookup(self._screen_bins, self._direction*pos.x())
        if i is not None:
            _, _, top, bottom = self._screen_bins[i]
            if top-2 <= pos.y() <= bottom+2:
                return dict(self._hits[i][1])
        return None


def balances(data, opening=None):
    """逐行输出变化前、变化后。小计或合计不重复写入累计量。"""
    running = None if opening is None else float(opening)
    for i, row in enumerate(rows(data)):
        if not isinstance(row, dict):
            raise ValueError(f"data[{i}] 需要 kind 和数值")
        kind = row.get("kind")
        if running is None and kind != "start":
            raise ValueError(f"data[{i}] 首项需要绝对余额")
        before = running if running is not None else 0.
        if kind in ("start", "delta"):
            if "value" not in row or not isfinite(row["value"]):
                raise ValueError(f"data[{i}].value 无效")
            if kind == "start" and i > 0:
                raise ValueError(f"data[{i}] 不能重复开始")
            running = float(row["value"]) + (before if kind == "delta" else 0.)
        elif kind not in ("subtotal", "total"):
            raise ValueError(f"data[{i}].kind 无效")
        yield kind, before, running


@builtin("waterfall")
class Waterfall(Layer):
    @classmethod
    def validate(cls, opt, option):
        tuple(balances(opt.get("data", []), opt.get("opening")))

    @staticmethod
    def bounds(opt):
        result = []
        for i, (_, before, after) in enumerate(balances(opt.get("data", []), opt.get("opening"))):
            result.extend(((i, before), (i, after), (i, 0.)))
        return result

    @staticmethod
    def retire(opt, data, count):
        opening = opt.get("opening")
        for _, _, opening in balances(data[:count], opening):
            pass
        return {"opening": opening}

    def build(self, geom):
        coord, p = self._coord, geom.plot
        data = self.opt.get("data", [])
        opening = self.opt.get("opening")
        version = (self._stream_revision, id(data), opening)
        if getattr(self, "_state_version", None) != version:
            self._state = list(balances(data, opening))
            self._state_version = version
        w = coord.x_axis.band_width(p.left(), p.right()) or p.width()/max(1, len(data))
        w = min(w, self.opt.get("maxBarWidth", 100)) * self.opt.get("barRatio", .64)
        self._values = []
        previous = None
        common = self.opt.get("itemStyle") or {}
        connector = {"type": "dashed", "width": 1., **(self.opt.get("connectorStyle") or {})}
        join = self.opt.get("connector", True)
        line = T("color.text.secondary")
        show = (self.opt.get("label") or {}).get("show")
        paints = {}
        dashes = {}
        default_connector = join and not self.opt.get("connectorStyle")
        for i, (kind, before, after) in enumerate(self._state):
            row = data[i]
            start = before if kind == "delta" else 0.
            a, b = coord.map_point(i, start), coord.map_point(i, after)
            if previous is not None and join:
                x, y = previous.x(), previous.y()
                end = a.x()-w*.5
                # 等距类目的虚线在每一列重新起算。只复用完全位于图内、跨度相同的路径。
                if default_connector and p.left()<=x<end<=p.right() and p.top()<=y<=p.bottom():
                    span = end-x
                    if span not in dashes:
                        from .primitives import _dash_path
                        path = _dash_path([QPointF(),QPointF(span,0)],QRectF(0,0,span,1),1.,"dashed")
                        dashes[span] = path,ink(None,line)
                    path,stroke = dashes[span]
                    geom.shape(path.translated(x,y),stroke=stroke)
                else:
                    geom.polyline([previous, QPointF(end, y)],connector,line)
            previous = QPointF(b.x()+w*.5, b.y())
            key = "totalStyle"
            if kind == "delta":
                key = "increaseStyle" if after>=before else "decreaseStyle"
            custom = row.get("itemStyle")
            if not custom and key in paints:
                radius,fill,stroke,border = paints[key]
            else:
                if key == "totalStyle":
                    base = self.color()
                else:
                    base = T("color.success" if key=="increaseStyle" else "color.danger")
                style = {**common, **(self.opt.get(key) or {}), **(custom or {})}
                radius,border = style.get("radius", 2),style.get("borderWidth", 0)
                fill,stroke = paint_fill(style,base),ink(style.get("borderColor"),base)
                if not custom:
                    paints[key] = radius,fill,stroke,border
            rect = QRectF(a.x()-w*.5, min(a.y(), b.y()), w, max(1., abs(a.y()-b.y())))
            shape = rectangle(rect, radius)
            geom.shape(shape, fill, stroke, border)
            value = after-before if kind == "delta" else after
            if show:
                label = f"{value:+g}" if kind == "delta" else f"{after:g}"
                geom.label(QRectF(rect.left(), max(p.top(), rect.top()-21), w, 20), label)
            self.hit(shape, i, value, rect.center(), id=row.get("id", i), x=i, kind=kind,
                     before=before, after=after, color=fill)
            self._values.append(self._hits[-1][1])

    def value_at_index(self, index):
        i = index + self._coord.x_axis.window_offset()
        return dict(self._values[i]) if 0 <= i < len(self._values) else None
