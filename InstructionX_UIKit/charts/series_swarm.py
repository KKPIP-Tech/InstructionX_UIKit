# -*- coding: utf-8 -*-
"""蜂群排布沿分组方向避让，数值轴不抖动。空间不足的样本保留原始记录。"""

from math import isfinite, sqrt
from numbers import Real

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, ellipse


def data(opt):
    for i, entry in enumerate(rows(opt.get("data", []))):
        fields = entry if isinstance(entry, dict) else {}
        group, value = fields.get("value", entry)
        if not isinstance(group, (str, Real)) or isinstance(group, Real) and not isfinite(group):
            raise ValueError("蜂群分组应为类目名称或数值下标")
        if value is None or not isfinite(value):
            continue
        yield i, group, value, fields.get("id", i)


def layout(anchors, distance, limit):
    """排序仅用于构造邻域，等值时按原始下标决定先后。"""
    active = []
    result = []
    for y, row in sorted(anchors, key=lambda item: (item[0], item[1][0])):
        active = [j for j in active if y-result[j][1] < distance]
        excluded = []
        for j in active:
            offset, py, _ = result[j]
            extent = sqrt(max(0., distance**2-(y-py)**2))
            excluded.append((offset-extent, offset+extent))
        left, right = -limit, limit
        candidates = []
        for a, b in sorted(excluded):
            if a >= left-1.e-8:
                candidates.append(float(np.clip(0., left, max(a, left))))
            left = max(left, b)
        if left <= right+1.e-8:
            candidates.append(max(0., left))
        choices = [x for x in candidates if abs(x) <= limit+1.e-8]
        if choices:
            active.append(len(result))
            result.append((min(choices, key=abs), y, [row]))
        else:
            nearest = min(active, key=lambda j: ((result[j][1]-y)**2, len(result[j][2]), abs(result[j][0])))
            result[nearest][2].append(row)
    return result


@builtin("beeswarm")
class Beeswarm(Layer):
    _point_hits = True

    @staticmethod
    def validate(opt, option):
        list(data(opt))
        for key in ("symbolSize", "groupWidth"):
            if not isfinite(opt.get(key, 1)) or opt.get(key, 1) <= 0:
                raise ValueError(f"{key} 必须为正数")

    @staticmethod
    def category_count(opt):
        return len({group for _, group, _, _ in data(opt)})

    @staticmethod
    def bounds(opt):
        groups = {}
        return [[groups.setdefault(key, len(groups)), v] for i, key, v, _ in data(opt)]

    def build(self, geom):
        p, c = geom.plot, self._coord
        groups = {}
        self._points = []
        for i, key, v, identity in data(self.opt):
            groups.setdefault(key, []).append((i, v, identity))
        if not groups:
            return
        d = self.opt.get("symbolSize", 8.)
        band = c.x_axis.band_width(p.left(), p.right()) or p.width()/len(groups)
        limit = max(0., (min(band*.88, self.opt.get("groupWidth", band))-d)*.5)
        palette = self.chart.palette()
        lo, hi = sorted((c.y_axis.vmin, c.y_axis.vmax))
        for j, (key, records) in enumerate(groups.items()):
            mid = (c.x_axis.map(key, p.left(), p.right()) if c.x_axis.type == "category"
                   else p.left()+(j+.5)*band)
            color = ink(self.opt.get("color"), palette[j % len(palette)], opacity=.85)
            entries = [(c.y_axis.map(v, p.bottom(), p.top()), (i, v, identity))
                       for i, v, identity in records if lo <= v <= hi]
            for x, y, group in layout(entries, d+1., limit):
                center = QPointF(mid+x, y)
                if not p.contains(center):
                    continue
                geom.dot(center, d*.5, color, ink(T("color.bg.elevated")), .7)
                if len(group) > 1:
                    geom.dot(center, d*.5, None, ink(T("color.text.primary")), 1.6)
                    if d >= 14:
                        geom.label(QRectF(center.x()-d*.5, y-d*.5, d, d), str(len(group)))
                i, v, identity = group[0]
                self.hit(ellipse(center, d*.5), i, v, center, group=key, color=color, id=identity, count=len(group),
                         sourceIndices=[r[0] for r in group], values=[r[1] for r in group])
                for index, value, uid in group:
                    self._points.append(dict(series=self.name, group=key, dataIndex=index, value=value,
                             id=uid, pos=QPointF(mid+x, c.y_axis.map(value, p.bottom(), p.top()))))

    def selected_in(self, rect):
        return [item for item in self._points if rect.contains(item["pos"])]

    @staticmethod
    def tooltip_value(hit):
        return f"{hit['group']}   {hit['value']:.5g}   n = {hit['count']}"
