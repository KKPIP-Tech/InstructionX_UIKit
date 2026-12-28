# -*- coding: utf-8 -*-
"""非对称误差区间与分档目标图，保留中心、上下界和参照目标的独立语义。"""

from math import isfinite

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, builtin
from .field_data import ordered
from .frames import rows
from .primitives import ink, rectangle, path_of


def _errors(opt):
    for i, item in enumerate(rows(opt.get("data", []))):
        fields = item if isinstance(item, dict) else {}
        row = fields.get("value", item)
        if row is None:
            continue
        if not isinstance(row, (list, tuple, np.ndarray)) or len(row) != 4:
            raise ValueError(f"data[{i}] 需要 [x, center, low, high]")
        x, center, low, high = row
        if x is None or not isinstance(x, str) and not isfinite(x):
            continue
        if center is None or not isfinite(center):
            continue
        if low is None or high is None or not isfinite(low) or not isfinite(high):
            low = high = None
        elif not low <= center <= high:
            raise ValueError(f"data[{i}] 中心必须位于上下界之间")
        yield i, fields, x, center, low, high


@builtin("errorBar")
class ErrorBar(Layer):
    @staticmethod
    def validate(opt, option):
        list(_errors(opt))
        for key in ("capWidth", "symbolSize"):
            if key in opt and (not isfinite(opt[key]) or opt[key] < 0):
                raise ValueError(f"{key} 必须是非负数")
        if opt.get("symbol", "circle") not in ("circle", "diamond", "square", "none"):
            raise ValueError("不支持的中心符号")

    @staticmethod
    def bounds(opt):
        return [[i if isinstance(x, str) else x, y] for i, _, x, c, lo, hi in _errors(opt)
                for y in ((lo, hi) if lo is not None else (c,))]

    @staticmethod
    def category_count(opt):
        return len(opt.get("data", []))

    def build(self, geom):
        c = self._coord
        cap = self.opt.get("capWidth", 14.)*.5
        size = self.opt.get("symbolSize", 8.)*.5
        symbol = self.opt.get("symbol", "circle")
        style = self.opt.get("lineStyle") or {}
        self._points = {}
        from .error_lines import draw
        if draw(self,geom,style,cap,size,symbol):
            return
        for i, row, x, center, low, high in _errors(self.opt):
            point = c.map_point(x, center)
            color = ink((row.get("itemStyle") or self.opt.get("itemStyle") or {}).get("color"), self.color())
            if low is not None:
                a, b = c.map_point(x, high), c.map_point(x, low)
                geom.polyline([a, b], style, color)
                for q in (a, b):
                    if cap:
                        geom.polyline([q-QPointF(cap, 0), q+QPointF(cap, 0)], style, color)
            else:
                a = b = point
            r = QRectF(point.x()-size, point.y()-size, 2*size, 2*size)
            if symbol == "circle":
                geom.dot(point, size, color)
            elif symbol == "square":
                geom.box(r, color)
            elif symbol == "diamond":
                d, e = QPointF(size, 0), QPointF(0, size)
                geom.shape(path_of([point-d, point-e, point+d, point+e], True), color)
            pad = max(size+2, cap)
            hit = QRectF(a, b).normalized().adjusted(-pad, -size-2, pad, size+2)
            self.hit(rectangle(hit), i, center, point, low=low, high=high, center=center, color=color, x=x,
                     id=row.get("id", i), definition=row.get("definition", self.opt.get("definition", "")),
                     sampleCount=row.get("sampleCount", self.opt.get("sampleCount")))
            self._points[i] = self._hits[-1][1]

    def value_at_index(self, index):
        return self._points.get(self._full_index(index))

    def _nearest_value(self, coord, anchor):
        return min((p for p in self._points.values() if not isinstance(p["x"], str)),
                   key=lambda p: abs(anchor-p["x"]), default=None)

    @staticmethod
    def tooltip_value(hit):
        text = f"{hit['center']:g}"
        if hit["low"] is not None:
            text += f"  [{hit['low']:g}, {hit['high']:g}]"
        if hit["definition"]:
            text += "   " + str(hit["definition"])
        if hit["sampleCount"] is not None:
            text += f"   n = {hit['sampleCount']}"
        return text


def _bullets(opt):
    for i, item in enumerate(rows(opt.get("data", []))):
        if not isinstance(item, dict) or not all(k in item for k in ("value", "target", "ranges")):
            raise ValueError(f"data[{i}] 缺少目标、实际值或分段")
        levels = ordered(item["ranges"], "ranges")
        base = item.get("base", opt.get("base", 0.))
        if not len(levels) or not all(map(isfinite, [base, item["value"], item["target"]])):
            raise ValueError(f"data[{i}] 需要非空区间和有限值")
        yield i, item, levels, base


@builtin("bullet")
class Bullet(Layer):
    horizontal = True

    @staticmethod
    def validate(opt, option):
        list(_bullets(opt))
        for name in ("barRatio", "rangeRatio"):
            if not 0 < opt.get(name, .5) <= 1:
                raise ValueError(f"{name} 必须在零和一之间")

    @staticmethod
    def category_count(opt):
        return len(opt.get("data", []))

    @staticmethod
    def bounds(opt):
        return [[i, value] for i, item, cuts, base in _bullets(opt)
                for value in (base, cuts[0], cuts[-1], item["value"], item["target"])]

    def build(self, geom):
        c, plot = self._coord, geom.plot
        hor = c._horizontal_bars
        axis = c.y_axis if hor else c.x_axis
        a, b = (plot.top(), plot.bottom()) if hor else (plot.left(), plot.right())
        step = axis.band_width(a, b) or (b-a)/max(1, self.category_count(self.opt))
        size = step*self.opt.get("rangeRatio", .68)*.5
        for i, item, thresholds, base in _bullets(self.opt):
            center = axis.map(i, a, b) if axis.type == "category" else a+(i+.5)*step

            def locate(v, offset=0.):
                if hor:
                    return QPointF(c.x_axis.map(v, plot.left(), plot.right()), center+offset)
                return QPointF(center+offset, c.y_axis.map(v, plot.bottom(), plot.top()))

            cuts = np.unique(np.r_[min(base, thresholds[0]), thresholds, max(base, thresholds[-1])])
            colors = item.get("rangeColors", self.opt.get("rangeColors", ()))
            for j, (l, h) in enumerate(zip(cuts, cuts[1:])):
                color = (ink(colors[j]) if j < len(colors)
                         else ink(T("color.text.secondary"), opacity=.12+.34*(j+1)/len(cuts)))
                geom.box(QRectF(locate(l, -size), locate(h, size)).normalized(), color)
            value, target = item["value"], item["target"]
            thickness = size*self.opt.get("barRatio", .42)
            rect = QRectF(locate(base, -thickness), locate(value, thickness)).normalized()
            geom.box(rect, ink(item.get("color"), self.color()))
            style = {"width": 3, **(self.opt.get("targetStyle") or {})}
            geom.polyline([locate(target, -size*.8), locate(target, size*.8)], style, ink(T("color.text.primary")))
            extent = QRectF(locate(min(value, target, cuts[0]), -size),
                            locate(max(value, target, cuts[-1]), size)).normalized()
            self.hit(rectangle(extent), i, value, locate(value), difference=value-target, target=target,
                     id=item.get("id", i), label=item.get("name", ""), ranges=thresholds.tolist(),
                     category=i, color=ink(item.get("color"), self.color()))

    @staticmethod
    def tooltip_value(hit):
        return f"{hit['label']}   {hit['value']:g} / {hit['target']:g}   Δ {hit['difference']:+g}".strip()
