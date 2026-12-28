# -*- coding: utf-8 -*-
"""价格分布和逐时段价量足迹。方向完全取自宿主给出的双侧数量。"""

from collections import defaultdict
from math import isfinite

import numpy as np
from PySide6.QtCore import QRectF

from ..theme import T
from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, rectangle


def _pairs(opt, profile):
    seen = set()
    for i, row in enumerate(rows(opt.get("data", []))):
        key = None
        if isinstance(row, dict):
            key = row.get("id")
            if key is not None:
                if key in seen:
                    raise ValueError(f"data[{i}].id 重复")
                seen.add(key)
            row = row.get("value")
        if not isinstance(row, (list, tuple, np.ndarray)) or len(row) != 4 or not all(map(isfinite, row)):
            raise ValueError(f"data[{i}] 需要四个有限数字")
        a, b, first, second = map(float, row)
        if min(first, second) < 0 or profile and a >= b:
            raise ValueError(f"data[{i}] 价位或数量无效")
        yield i, a, b, first, second


def _levels(opt):
    group = defaultdict(list)
    for i, a, b, buy, sell in _pairs(opt, True):
        group[a, b].append((i, buy, sell))
    prev = None
    for (a, b), entries in sorted(group.items()):
        if prev is not None and a < prev:
            raise ValueError("价格档有重叠")
        prev = b
        ids, buy, sell = zip(*entries)
        yield a, b, sum(buy), sum(sell), ids


def _colors(opt):
    return ink(opt.get("buyColor"), T("color.success")), ink(opt.get("sellColor"), T("color.danger"))


def _positive(opt, key, default):
    result = float(opt.get(key, default))
    if not isfinite(result) or result <= 0.:
        raise ValueError(f"{key} 必须为正数")
    return result


@builtin("volumeProfile")
class VolumeProfile(Layer):
    @staticmethod
    def validate(opt, option):
        list(_levels(opt))
        if not 0 <= opt.get("gap", .1) < 1:
            raise ValueError("gap 需要在零至一之间")

    @staticmethod
    def bounds(opt):
        levels = list(_levels(opt))
        if not levels:
            return []
        return [[0., levels[0][0]], [max(r[2]+r[3] for r in levels), levels[-1][1]]]

    def build(self, geom):
        p, coord = geom.plot, self._coord
        view = coord.y_axis
        lower,upper = sorted((view.vmin,view.vmax))
        levels = [r for r in _levels(self.opt) if r[0] < upper and r[1] > lower]
        self.total = sum(r[2]+r[3] for r in levels)
        self.peak = max((r[2]+r[3] for r in levels), default=0)
        good, bad = _colors(self.opt)
        gap = self.opt.get("gap", .1)
        for low, high, buy, sell, ids in levels:
            a, b = coord.map_point(0., high), coord.map_point(buy+sell, low)
            rect = QRectF(a, b).normalized()
            pad = rect.height()*gap*.5
            rect.adjust(0, pad, 0, -pad)
            if not rect.intersects(p):
                continue
            total = buy+sell
            x = coord.map_point(buy, high).x()
            for l, r, c in ((a.x(), x, good), (x, b.x(), bad)):
                if l != r:
                    geom.box(QRectF(min(l,r), rect.top(), abs(r-l), rect.height()), c)
            peak = self.peak == total and total > 0
            if peak:
                geom.box(rect, None, ink(self.opt.get("peakColor"), T("color.text.primary")), 1.8)
            self.hit(rectangle(rect), ids[0], total, rect.intersected(p).center(),
                     low=low, high=high, buy=buy, sell=sell, share=total/self.total if self.total else 0.,
                     sourceIndices=list(ids), rawValue=[low, high, buy, sell], peak=peak)

    def hit_test(self, pos):
        hit = super().hit_test(pos)
        if hit:
            left, right = _colors(self.opt)
            hit["color"] = left if self._coord.invert_x(pos) < hit["buy"] else right
        return hit

    @staticmethod
    def tooltip_value(hit):
        return (f"{hit['low']:g}–{hit['high']:g}   {hit['buy']:g} + {hit['sell']:g}"
                f"   {hit['share']:.2%}")


@builtin("footprint")
class Footprint(Layer):
    @staticmethod
    def validate(opt, option):
        list(_pairs(opt, False))
        for key in ("timeStep", "priceStep", "imbalance", "labelWidth", "labelHeight"):
            _positive(opt, key, 1.)

    @staticmethod
    def bounds(opt):
        rows = list(_pairs(opt, False))
        if not rows:
            return []
        x, y = np.array(rows)[:, 1:3].T
        a, b = opt.get("timeStep", 1.)*.5, opt.get("priceStep", 1.)*.5
        return [[x.min()-a, y.min()-b], [x.max()+a, y.max()+b]]

    def build(self, geom):
        step = self.opt.get("priceStep", 1.)
        span = self.opt.get("timeStep", 1.)
        coord = self._coord
        p = geom.plot
        w = max(1.e-12, abs(coord.map_point(span, 0).x()-coord.map_point(0, 0).x()))
        h = max(1.e-12, abs(coord.map_point(0, step).y()-coord.map_point(0, 0).y()))
        # 同档位合并。单元小于一物理像素时按可见像素桶合并，保留完整原始编号。
        buckets = defaultdict(list)
        ratio = self.chart.devicePixelRatioF()
        for i, time, price, bid, ask in _pairs(self.opt, False):
            q = coord.map_point(time, price)
            if not p.adjusted(-w/2, -h/2, w/2, h/2).contains(q):
                continue
            key = (time if w*ratio >= 1 else int(q.x()*ratio),
                   price if h*ratio >= 1 else int(q.y()*ratio))
            buckets[key].append((i, time, price, bid, ask))
        totals = []
        for entries in buckets.values():
            ids, a, b, bid, ask = zip(*entries)
            totals.append((ids, min(a), max(a), min(b), max(b), sum(bid), sum(ask)))
        self.totals = (sum(r[-2] for r in totals), sum(r[-1] for r in totals))
        top = max((r[-1]+r[-2] for r in totals), default=0) or 1.
        good, bad = _colors(self.opt)
        for ids, left, right, low, high, bid, ask in totals:
            a, b = coord.map_point(left-span*.5, high+step*.5), coord.map_point(right+span*.5, low-step*.5)
            rect = QRectF(a, b).normalized()
            rect.setWidth(max(rect.width(), 1/ratio))
            rect.setHeight(max(rect.height(), 1/ratio))
            imbalance = max(bid, ask) > 0 and max(bid, ask) >= min(bid, ask)*self.opt.get("imbalance", 3.)
            fill = ink(good if ask >= bid else bad, opacity=.12+.55*(bid+ask)/top)
            edge = (good if ask >= bid else bad) if imbalance else ink(T("color.border"))
            geom.box(rect, fill, edge, 1.5 if imbalance else .6)
            text = f"{bid:g} × {ask:g}"
            if (rect.width() >= max(self.opt.get("labelWidth", 56), len(text)*7)
                    and rect.height() >= self.opt.get("labelHeight", 18)):
                geom.label(rect, text)
            self.hit(rectangle(rect), ids[0], ask-bid, rect.center(), bid=bid, ask=ask,
                     imbalance=imbalance, color=good if ask>=bid else bad, sourceIndices=list(ids), rawValue=[bid, ask],
                     timeRange=(left, right), priceRange=(low, high))

    @staticmethod
    def tooltip_value(hit):
        return f"{hit['bid']:g} × {hit['ask']:g}   Δ {hit['value']:+g}"
