# -*- coding: utf-8 -*-
"""基础折线在统计、行情和相轨迹中的可选几何。连续段各自闭合，不跨越缺测。"""

from bisect import bisect_right
from math import hypot, isfinite

from PySide6.QtCore import QPointF

from ..theme import T
from .core import parse_data_point
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink, paint_fill, path_of
from .series_field import arrow
from .template_layers import marker


def knots(data):
    for i, item in enumerate(rows(data)):
        x,y = parse_data_point(item, i)
        meta = item if isinstance(item,dict) else {}
        yield i,x,y,meta


def _reduce(part, base, dpr):
    """按原顺序保留逐列极值、首尾和跨过基线的点对。"""
    if len(part) < 4:
        return part
    keep, group = set(), []
    last = None
    for i, (pos,_,_,y,_) in enumerate(part):
        column = int(pos.x()*dpr)
        if column != last:
            if group:
                keep.update((i-1,min(group)[1],max(group)[1]))
            last,group = column,[]
            keep.add(i)
        group.append((y,i))
        if i and (part[i-1][3] < base) != (y < base):
            keep.update((i-1,i))
    keep.update((len(part)-1,min(group)[1],max(group)[1]))
    return [part[i] for i in sorted(keep)]


@mode("line","profile")
class Profile(Layer):
    @staticmethod
    def validate(opt, option):
        if not isfinite(opt.get("baseline",0)):
            raise ValueError("baseline 需要有限值")
        if not isfinite(opt.get("arrowInterval",84.)) or opt.get("arrowInterval",84.)<=0:
            raise ValueError("arrowInterval 需要正数")
        if opt.get("step") not in (None,"start","end","middle"):
            raise ValueError("step 无效")
        previous = None
        for i,x,y,meta in knots(opt.get("data", [])):
            if y is None:
                continue
            if (option.get("xAxis") or {}).get("scale") == "log" and not x > 0:
                raise ValueError(f"data[{i}].x 对数坐标要求正频率")
            if opt.get("cumulative") and previous is not None and x < previous:
                raise ValueError(f"data[{i}].x 需要非递减")
            previous = x

    @staticmethod
    def bounds(opt):
        pts = [(x if not isinstance(x,str) else i, y) for i,x,y,_ in knots(opt.get("data",[]))
               if y is not None]
        if not pts:
            return []
        x,y = zip(*pts)
        base = opt.get("baseline",y[0])
        return [[min(x),min(min(y),base)],[max(x),max(max(y),base)]]

    def build(self, geom):
        p, c = geom.plot,self._coord
        self.runs, self._lookup = [], []
        part = []
        style = self.opt.get("lineStyle") or {}
        area = self.opt.get("areaStyle")
        base = self.opt.get("baseline",0)
        color = self.color()
        step = self.opt.get("step")
        for i,x,y,meta in knots(self.opt.get("data",[])):
            if y is None or meta.get("breakBefore"):
                if part:
                    self.runs.append(part)
                part = []
                if y is None:
                    continue
            q = c.map_point(x,y)
            part.append((q,i,x,y,meta))
            self._lookup.append(part[-1])
        if part:
            self.runs.append(part)
        self._lookup.sort(key=lambda a:a[0].x())
        self._xs = [entry[0].x() for entry in self._lookup]
        self.visible_runs = []
        self._pick_strokes = None
        for run in self.runs:
            if len(run)>p.width()*2 and not self.opt.get("orderedPath"):
                run = _reduce(run,base,self.chart.devicePixelRatioF())
            self.visible_runs.append(run)
            points = []
            for point,idx,x,y,meta in run:
                if step and points:
                    prev = points[-1]
                    mid = prev.x() if step=="start" else point.x() if step=="end" else (prev.x()+point.x())*.5
                    points.extend((QPointF(mid,prev.y()),QPointF(mid,point.y())))
                points.append(point)
            if area is not None and len(points)>1:
                by = c.y_axis.map(base,p.bottom(),p.top())
                shape = path_of([QPointF(points[0].x(),by),*points,QPointF(points[-1].x(),by)],True)
                geom.shape(shape,paint_fill(area,color,.25))
            geom.polyline(points,style,color)
            if len(points)==1:
                geom.dot(points[0], max(style.get("width",2.),2.),color)
            if self.opt.get("direction"):
                spacing = self.opt.get("arrowInterval",84.)
                distance = 0.
                for a,b in zip(points,points[1:]):
                    d = b-a
                    length = hypot(d.x(),d.y())
                    if length and (distance+length>=spacing or len(points)==2):
                        mid = (a+b)*.5
                        axis = d*(6/length)
                        arrow(geom,mid-axis,mid+axis,color,style.get("width",2.),6.)
                        distance = 0.
                    distance += length
            if self.opt.get("endpoints"):
                for k,q in enumerate((points[0],points[-1])):
                    geom.shape(marker(q,8,"circle" if k==0 else "diamond"),
                               ink(T("color.success" if k==0 else "color.danger")))

    def _info(self,node):
        point,i,x,y,meta = node
        return dict(series=self.name,index=i,dataIndex=i,x=x,value=y,pos=point,
                    rawValue=meta.get("rawValue",[x,y]),**meta.get("details",{}))

    def _near(self, x):
        if not self._xs:
            return None
        k = bisect_right(self._xs,x)
        if self.opt.get("cumulative"):
            return self._lookup[k-1] if k else None
        return min(self._lookup[max(0,k-1):k+1],key=lambda n:abs(n[0].x()-x))

    def _nearest_value(self, coord, x):
        node = self._near(coord.x_axis.map(x,coord.plot.left(),coord.plot.right()))
        return self._info(node) if node else None

    def value_at_index(self, index):
        return self._nearest_value(self._coord,self._full_index(index))

    def hit_test(self, pos):
        match = self._stroke_hit(pos, self._coord)
        return match[1] if match else None

    def _stroke_hit(self, pos, coord, *, axis=False):
        if not self._geometry.plot.contains(pos):
            return None
        if self.opt.get("cumulative"):
            node = self._near(pos.x())
            if node is not None:
                result = self._info(node)
                result["threshold"] = coord.invert_x(pos)
                return None, result
            return None
        from .stroke import Stroke
        if self._pick_strokes is None:
            self._pick_strokes = [Stroke([row[0] for row in run], step=self.opt.get("step"))
                                  for run in self.visible_runs]
        best = None
        for stroke, run in zip(self._pick_strokes, self.visible_runs):
            nearest = stroke.nearest(pos, self._geometry.plot, float("inf") if axis else 14.)
            if nearest and (best is None or nearest[0]<best[0]):
                best = nearest[0], self._info(run[nearest[1]])
        return best

    def tooltip_value(self, hit):
        from .readout import render
        x = render(hit["x"], {"_source":True, "_significant":6})
        text = render(hit["value"], {"unit":self.opt.get("unit") or "", "_source":True, "_significant":6})
        if self._coord.x_axis.type != "category" and not (
                self.chart.tooltip.trigger == "axis" and (
                    self._coord.x_axis.opt.get("unit") or hasattr(self._coord.x_axis, "label"))):
            text = f"{x}   {text}"
        if "threshold" in hit:
            text = f"≤ {hit['threshold']:.5g}   {hit['value']:.2%}"
        if "quantity" in hit:
            text += f"   Δ {hit['quantity']:.5g}"
        if "frequency" in hit and (hit["frequency"] != hit["x"] or self.chart.tooltip.trigger != "axis"):
            text += f"   f={hit['frequency']:.5g}"
        if "time" in hit:
            text += f"   t={hit['time']:.5g}"
        return text
