# -*- coding: utf-8 -*-
"""按泳道绘制时段或离散脉冲。聚合只改变显示，选区和时段返回原始事件。"""

from collections import defaultdict
from math import isfinite
from numbers import Integral

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, rectangle


def _lanes(opt, pulse=False):
    known = set()
    for i, item in enumerate(rows(opt.get("data", []))):
        meta = item if isinstance(item, dict) else None
        raw = meta.get("value",item) if meta is not None else item
        if not isinstance(raw, (list, tuple, np.ndarray)) or len(raw) != (3 if pulse else 4):
            raise ValueError(f"data[{i}] 需要泳道、时间和事件信息")
        if pulse:
            row,start,state = raw
            end = start
        else:
            row,start,end,state = raw
        if end is None:
            end = opt.get("now")
        if (not isinstance(row,str) and
                ((type(row) is not int and not isinstance(row,Integral)) or row<0)):
            raise ValueError(f"data[{i}] 泳道需要非负编号或标签")
        if end is None or not isfinite(start) or not isfinite(end) or end < start:
            raise ValueError(f"data[{i}] 时段起止顺序错误")
        identity = state if pulse else (i if meta is None else meta.get("id",i))
        key = row, identity
        if key in known:
            if pulse:
                continue
            raise ValueError(f"data[{i}] 时段标识重复")
        known.add(key)
        yield i, row, start, end, state, identity


class _StatusRows(list):
    """只在组件自有的完整快照上保存解析结果，不在用户行上缓存。"""

    __slots__ = ("entries",)

    def __deepcopy__(self, memo):
        return [row.copy() for row in self]


def _closed_rows(data):
    # 普通定长数值时段的 id 为唯一的原始行号。开放时段、对象 id、
    # 自定义值与错误输入仍由 _lanes 检查，保留原有报错位置和去重语义。
    result = _StatusRows()
    entries = []
    for i, item in enumerate(data):
        if type(item) not in (list, tuple) or len(item) != 4:
            return None
        lane, start, end, state = item
        if (type(lane) is not int or lane < 0 or type(state) not in (str, int)
                or type(start) not in (int, float) or type(end) not in (int, float)
                or not isfinite(start) or not isfinite(end) or end < start):
            return None
        result.append([lane, start, end, state])
        entries.append((i, lane, start, end, state, i))
    result.entries = entries
    return result


def _records(opt, pulse):
    data = opt.get("data")
    if not pulse and isinstance(data, _StatusRows):
        return data.entries
    return list(_lanes(opt, pulse))


def _count(names):
    return max(len(names),max((int(i)+1 for i in names if not isinstance(i,str)),default=0))


class Lanes(Layer):
    horizontal = True
    pulse = False

    @classmethod
    def validate(cls, opt, option):
        _records(opt, cls.pulse)
        for key in ("rowHeight", "lineWidth", "hitRadius"):
            if key in opt and (not isfinite(opt[key]) or opt[key] <= 0):
                raise ValueError(f"{key} 必须为正数")

    @classmethod
    def category_count(cls, opt):
        return _count({item[1] for item in _lanes(opt,cls.pulse)})

    @classmethod
    def extent_and_count(cls, opt):
        data = _records(opt, cls.pulse)
        if not data:
            return [],0
        count = _count({r[1] for r in data})
        # 水平图按 [类目, 数值] 送入共享量程计算。
        return [[0,min(r[2] for r in data)],[max(1,count),max(r[3] for r in data)]],count

    @classmethod
    def bounds(cls, opt):
        return cls.extent_and_count(opt)[0]

    def prepare(self, geom):
        self.entries = _records(self.opt, self.pulse)
        self.names = list(dict.fromkeys(x[1] for x in self.entries))
        self._pick = []
        c, p = self._coord, geom.plot
        n = _count(self.names)
        self.band = c.y_axis.band_width(p.top(), p.bottom()) or p.height()/max(n, 1)
        self.height = min(self.band, self.opt.get("rowHeight", self.band*.7))

    def point(self, row, time):
        p = self._geometry.plot
        c = self._coord
        x = c.x_axis.map(time, p.left(), p.right())
        if c.y_axis.type == "category":
            y = c.y_axis.map(row, p.top(), p.bottom())
        else:
            y = p.top()+self.band*((self.names.index(row) if isinstance(row, str) else row)+.5)
        return QPointF(x, y)

    def selected_in(self, rect):
        return [dict(info) for shape, info in self._pick if shape.intersects(rect)]


@builtin("statusTimeline")
class StatusTimeline(Lanes):
    def data(self):
        rows = self.opt.get("data")
        if isinstance(rows, _StatusRows):
            return [row.copy() for row in rows]
        return super().data()

    def build(self, geom):
        self.prepare(geom)
        palette = self.chart.palette()
        colors = self.opt.get("stateColors") or {}
        from .status_regions import Projection, Hits, merge, draw
        projection = Projection(self)
        self._hits = Hits(self.name,self.entries,projection)
        self.merged = merge(self.entries,self.opt.get("merge",True))
        states = dict.fromkeys(x[4] for x in self.entries)
        style = self.opt.get("itemStyle") or {}
        fills = {s:ink(colors.get(s),palette[i%len(palette)],style.get("opacity",.84))
                 for i,s in enumerate(states)}
        self._state_colors = fills
        border = ink(style.get("borderColor"),T("color.bg.elevated"))
        hatch = ink(T("color.bg.elevated"),opacity=.62)
        regions = projection.rectangles(self.merged,0)
        if draw(self,geom,regions,fills,border,hatch,style):
            return
        ids,left,right,top = regions
        for k,x,end,y in zip(ids.tolist(),left.tolist(),right.tolist(),top.tolist()):
            state = self.merged[k][1]
            color = fills[state]
            region = QRectF(x,y,end-x,self.height)
            geom.box(region, color, border,
                     style.get("borderWidth", 1.), style.get("radius", 2.))
            if state in self.opt.get("hatchedStates", ()):
                visible = region.intersected(geom.plot)
                for x in np.arange(visible.left(), visible.right(), 7.):
                    width = min(visible.right()-x, visible.height())
                    geom.line([QPointF(x, visible.bottom()), QPointF(x+width, visible.bottom()-width)],
                              hatch)

    def hit_test(self,pos):
        if self._hits and self._geometry.plot.contains(pos):
            hit = self._hits.at(pos)
            if hit:
                return dict(hit, color=self._state_colors[hit["state"]])

    def selected_in(self,rect):
        return self._hits.selected(rect) if self._hits else []

    @staticmethod
    def tooltip_value(hit):
        return f"{hit['lane']}   {hit['state']}   [{hit['start']:g}, {hit['end']:g})   Δ {hit['duration']:g}"


@builtin("eventRaster")
class EventRaster(Lanes):
    pulse = True

    def build(self, geom):
        self.prepare(geom)
        palette = self.chart.palette()
        groups = defaultdict(list)
        ratio = self.chart.devicePixelRatioF()
        for i, row, t, _, _, identity in self.entries:
            pt = self.point(row, t)
            if geom.plot.contains(pt):
                groups[row, int(pt.x()*ratio)].append((i, t, identity, pt))
                info = dict(series=self.name, dataIndex=i, value=t, lane=row, id=identity, x=t, pos=pt)
                self._pick.append((QRectF(pt.x()-.01, pt.y()-.01, .02, .02), info))
        self.columns = groups
        max_count = max(map(len, groups.values()), default=1)
        height = self.height
        for (row, _), bucket in groups.items():
            count = len(bucket)
            i, t, identity, p = bucket[0]
            width = min(5., self.opt.get("lineWidth", 1.35)*np.sqrt(count))
            c = ink(self.opt.get("color"), palette[self.names.index(row) % len(palette)],
                    opacity=.64+.36*count/max_count)
            geom.line([p-QPointF(0, height*.5), p+QPointF(0, height*.5)], c, width)
            r = max(width*.5, self.opt.get("hitRadius", 3.))
            self.hit(rectangle(QRectF(p.x()-r, p.y()-height*.5, 2*r, height)), i, t, p,
                     x=t, count=count, color=c, lane=row, id=identity, ids=[a[2] for a in bucket],
                     times=[a[1] for a in bucket], sourceIndices=[a[0] for a in bucket])

    def hit_test(self, pos):
        if self._geometry.plot.contains(pos):
            return min((dict(info) for path, info in self._hits if path.contains(pos)),
                       key=lambda r: abs(r["pos"].x()-pos.x()), default=None)
        return None

    @staticmethod
    def tooltip_value(hit):
        return f"{hit['lane']}   {hit['x']:g}   × {hit['count']}"
