# -*- coding: utf-8 -*-
"""数值分箱和增减柱。真实边界、分母与累计值保留到交互层。"""

from math import isfinite

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, builtin
from .field_data import finite_array, ordered
from .frames import rows
from .primitives import ink, paint_fill, rectangle


def histogram_bins(samples, edges):
    """按指定边界对样本分箱。末箱含右端，超出范围的样本不计数。"""
    cuts = ordered(edges, "edges")
    if len(cuts) < 2:
        raise ValueError("至少需要两个分箱端点")
    data = finite_array(samples, "samples", 1, allow_missing=True)
    counts, _ = np.histogram(data[np.isfinite(data)], bins=cuts)
    return [[float(a), float(b), int(n)] for a, b, n in zip(cuts, cuts[1:], counts)]


def _bins(opt):
    mode = opt.get("binMode", "explicit")
    if mode not in ("explicit", "samples"):
        raise ValueError("未知分箱模式")
    data = rows(opt.get("data", []))
    if mode == "samples":
        data = histogram_bins(data, opt.get("edges", []))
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
        self._bins = _bins(self.opt)
        style = self.opt.get("itemStyle") or {}
        for i, (lo, hi, count, height) in enumerate(self._bins):
            a, b = self._coord.map_point(lo, 0), self._coord.map_point(hi, height)
            rect = QRectF(a, b).normalized()
            item = rectangle(rect)
            edge = ink(style.get("borderColor"), T("color.bg.base"))
            geom.shape(item, paint_fill(style, self.color(), .86), edge, style.get("borderWidth", 1))
            self.hit(item, i, count, rect.center(), bounds=(lo, hi), left=lo, right=hi,
                     height=height, count=count, rightClosed=i == len(self._bins)-1)

    def _nearest_value(self, coord, anchor):
        for _, item in self._hits:
            if item["left"] <= anchor < item["right"] or (
                    item["rightClosed"] and anchor == item["right"]):
                return dict(item)
        return None

    def hit_test(self, pos):
        if not self._geometry.plot.contains(pos):
            return None
        info = self._nearest_value(self._coord, self._coord.invert_x(pos))
        if info is not None:
            base = self._coord.map_point(info["left"], 0).y()
            top = self._coord.map_point(info["right"], info["height"]).y()
            if top-2 <= pos.y() <= base+2:
                return info
        return None
