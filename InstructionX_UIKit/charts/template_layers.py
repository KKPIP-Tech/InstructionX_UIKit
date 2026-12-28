# -*- coding: utf-8 -*-
"""组合模板使用的基础系列样式。旧图和宿主自定义系列保留原注册分派。"""

from math import isfinite

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink, path_of, ellipse, rectangle


def marker(center, size, kind):
    r = size*.5
    if kind == "circle":
        return ellipse(center,r)
    if kind == "rect":
        return rectangle(QRectF(center.x()-r,center.y()-r,size,size))
    shapes = {
        "diamond": [(0,-1),(1,0),(0,1),(-1,0)],
        "triangle": [(0,-1),(1,1),(-1,1)],
        "cross": [(-1,-.7),(-.7,-1),(0,-.3),(.7,-1),(1,-.7),(.3,0),
                  (1,.7),(.7,1),(0,.3),(-.7,1),(-1,.7),(-.3,0)],
    }
    return path_of([center+QPointF(r*u,r*v) for u,v in shapes[kind]], True)


def check_symbol(kind):
    if kind not in ("circle", "rect", "diamond", "triangle", "cross"):
        raise ValueError("symbol 形状不受支持")


def _samples(opt):
    for i,item in enumerate(rows(opt.get("data", []))):
        meta = item if isinstance(item,dict) else {}
        x,y = meta.get("value", item)
        if not isfinite(x) or not isfinite(y):
            continue
        yield i,meta,x,y


@mode("scatter", "samples")
class Samples(Layer):
    _point_hits = True

    @staticmethod
    def validate(opt, option):
        check_symbol(opt.get("symbol","circle"))
        if not isfinite(opt.get("symbolSize",8)) or opt.get("symbolSize",8) <= 0:
            raise ValueError("symbolSize 需要正数")
        for i,meta,x,y in _samples(opt):
            if "symbol" in meta:
                check_symbol(meta["symbol"])
            if abs(meta.get("offset",0)) > .5:
                raise ValueError(f"data[{i}].offset 超出所在分组")

    def build(self, geom):
        style = self.opt.get("itemStyle") or {}
        pitch = self._coord.x_axis.band_width(0., geom.plot.width())
        for i,meta,x,y in _samples(self.opt):
            pos = self._coord.map_point(x,y)+QPointF(meta.get("offset",0)*pitch,0)
            kind = meta.get("symbol", self.opt.get("symbol","circle"))
            size = meta.get("symbolSize", self.opt.get("symbolSize",8))
            shape = marker(pos, size, kind)
            base = ink(style.get("color"), self.color())
            if meta.get("accent"):
                base = ink(self.opt.get("accentColor"), T("color.danger"))
            color = ink(meta.get("color"), base, style.get("opacity",.85))
            border = ink(style.get("borderColor"),base)
            geom.shape(shape, color, border, style.get("borderWidth",1.))
            self.hit(ellipse(pos,max(4,size*.5)), i, y, pos, x=x, color=color, rawValue=meta.get("rawValue", [x,y]),
                     **meta.get("details",{}))

    @staticmethod
    def tooltip_value(hit):
        x = hit.get("group", f"{hit['x']:.5g}")
        text = f"{x}   {hit['value']:.5g}"
        if "probability" in hit:
            text += f"   p={hit['probability']:.3g}"
        if "difference" in hit:
            text += f"   Δ={hit['difference']:.4g}"
        if "pair" in hit:
            text += f"   ({hit['pair'][0]:g}, {hit['pair'][1]:g})"
        return text

    def selected_in(self, rect):
        return [dict(info) for _,info in self._hits if rect.contains(info["pos"])]


@mode("heatmap", "correlation")
class Correlation(Layer):
    @staticmethod
    def validate(opt, option):
        from .core import default_palette
        from .intensity import Scale
        Scale(opt,np.array([-1.,1.]),np.ones(2,bool),default_palette())
        size,seen = len(opt.get("variables",[])),set()
        if not isinstance(opt.get("precision",2),int) or not 0 <= opt.get("precision",2)<=12:
            raise ValueError("precision 需要 0 到 12 的整数")
        for x,y,v in rows(opt.get("data", [])):
            if not (0 <= x < size and int(x)==x and 0 <= y < size and int(y)==y) or (x,y) in seen:
                raise ValueError("相关性单元下标越界或重复")
            seen.add((x,y))
            if v is not None and not np.isnan(v) and not -1 <= v <= 1:
                raise ValueError("相关系数超出 [-1,1]")

    def build(self, geom):
        from .intensity import Scale
        names = self.opt["variables"]
        c,p = self._coord,geom.plot
        w,h = c.x_axis.band_width(0,p.width()),c.y_axis.band_width(0,p.height())
        scale = Scale(self.opt, np.array([-1.,1.]),np.ones(2,bool), self.chart.palette())
        precision = self.opt.get("precision",2)
        for i, (x,y,value) in enumerate(rows(self.opt["data"])):
            pos = c.map_point(x,y)
            area = QRectF(pos.x()-w*.5,pos.y()-h*.5,w,h)
            valid = value is not None and np.isfinite(value)
            bg = scale.color(value) if valid else ink(scale.opt.get("missingColor"), T("color.border"))
            geom.box(area.adjusted(.5,.5,-.5,-.5), bg)
            label = f"{value:.{precision}f}" if valid else self.opt.get("missingText","–")
            if w > len(label)*7 and h > 17 and self.opt.get("showLabel",True):
                text = max((ink(T("color.text.primary")), ink(T("color.bg.elevated"))),
                           key=lambda col: _contrast(col,bg))
                geom.label(area, label, text)
            self.hit(rectangle(area), i, value if valid else None, pos, valid=bool(valid), color=bg, cell=[x,y],
                     variables=[names[int(x)],names[int(y)]], rawValue=[x,y,value], display=label)

    @staticmethod
    def tooltip_value(hit):
        return f"{' × '.join(map(str,hit['variables']))}   {hit['display']}"


def _contrast(a,b):
    def luma(c):
        rgb = np.array(c.getRgbF()[:3])
        return .05+np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4) @ [.2126,.7152,.0722]
    x,y = luma(a),luma(b)
    return max(x,y)/min(x,y)


@mode("bar","rose")
class Rose(Layer):
    grid = False

    @staticmethod
    def validate(opt, option):
        directions = (option.get("angleAxis") or {}).get("data", [])
        if len(directions)<3 or len(opt["data"])!=len(directions):
            raise ValueError("至少需要三个风向且分档数据与风向一一对应")
        if not 0<=opt.get("gap",.12)<1:
            raise ValueError("gap 需要 [0,1)")
        if any(not isfinite(x) or x<0 for x in rows(opt["data"])):
            raise ValueError("分档频率应为非负有限值")
        limit = (option.get("radiusAxis") or {}).get("max",0)
        if opt.get("coordinateSystem")!="polar" or not isfinite(limit) or limit<=0:
            raise ValueError("扇区需要极坐标及正的径向上界")
        peers = [s for s in option["series"] if isinstance(s,dict) and s.get("chartMode")=="rose"]
        if any(sum(v)>limit+1.e-12 for v in zip(*(rows(s["data"]) for s in peers))):
            raise ValueError("风向累计值超出径向量程")

    def build(self, geom):
        from .._draw import annular_sector
        c = self._coord
        n = len(self.opt["data"])
        angle = 360./n
        sweep = angle*(1.-self.opt.get("gap",.12))
        peer = [r for r in self.chart.series_renderers if type(r) is type(self) and r.visible]
        before = [r for r in peer if r._series_index < self._series_index]
        for i,value in enumerate(rows(self.opt["data"])):
            if not value:
                continue
            a = sum(r.opt["data"][i] for r in before)
            total = sum(r.opt["data"][i] for r in peer)
            inner,outer = c.radius*a/c.radius_axis.vmax,c.radius*(a+value)/c.radius_axis.vmax
            def ring(r):
                return QRectF(c.center.x()-r,c.center.y()-r,2*r,2*r)
            shape = annular_sector(ring(outer),ring(inner) if a else None,90.-i*angle+sweep*.5,-sweep)
            geom.shape(shape,self.color(),ink(T("color.bg.elevated")),.75)
            pos = c.map_point(i,a+value*.5)
            self.hit(shape,i,value,pos,direction=c.angle_axis.categories[i],band=self.name,rawValue=value,
                     total=total,calm=self.opt.get("calm",0.))

    @staticmethod
    def tooltip_value(hit):
        return f"{hit['direction']}   {hit['value']:g}   Σ {hit['total']:g}"


@mode("lines","stems")
class Stems(Layer):
    @staticmethod
    def validate(opt,option):
        if not isfinite(opt.get("baseline",0.)):
            raise ValueError("基线需要有限值")
        previous = None
        for i,meta,x,y in _samples(opt):
            if previous is not None and x<=previous:
                raise ValueError(f"data[{i}] 采样下标需要递增")
            previous = x

    @staticmethod
    def bounds(opt):
        data = list(_samples(opt))
        baseline = opt.get("baseline",0.)
        if not data:
            return []
        return [[data[0][2],min(baseline,min(y for _,_,_,y in data))],
                [data[-1][2],max(baseline,max(y for _,_,_,y in data))]]

    def build(self,geom):
        style = self.opt.get("lineStyle") or {}
        base = self.opt.get("baseline",0.)
        p,c = geom.plot,self._coord
        by = c.map_point(0,base).y()
        geom.line([QPointF(p.left(),by),QPointF(p.right(),by)],ink(T("color.border.strong")))
        self.samples = []
        self.gaps = []
        last = None
        for i,meta,x,y in _samples(self.opt):
            if last is not None and x-last>self.opt.get("interval",1.)*1.000001:
                self.gaps.append((last,x))
                a,b = c.map_point(last,base),c.map_point(x,base)
                if self.opt.get("showGaps",True):
                    geom.box(QRectF(a.x(),p.top(),b.x()-a.x(),p.height()),ink(T("color.warning"),opacity=.12))
            last = x
            q = c.map_point(x,y)
            self.samples.append((i,x,y,q))
            geom.polyline([QPointF(q.x(),by),q],style,self.color())
            hit = QRectF(q.x()-3,min(by,q.y())-2,6,abs(by-q.y())+4)
            self.hit(rectangle(hit),i,y,q,x=x,rawValue=meta.get("rawValue",[x,y]))

    def step_sample(self, cursor, key):
        from PySide6.QtCore import Qt
        from bisect import bisect_right,bisect_left
        xs = [s[1] for s in self.samples]
        if not xs:
            return False
        if key==Qt.Key_Home:
            idx=0
        elif key==Qt.Key_End:
            idx=-1
        elif key==Qt.Key_Right:
            idx=0 if cursor is None else min(len(xs)-1,bisect_right(xs,cursor))
        elif key==Qt.Key_Left:
            idx=-1 if cursor is None else max(0,bisect_left(xs,cursor)-1)
        else:
            return False
        i,x,y,q = self.samples[idx]
        self.chart.set_cursor(x,origin="keyboard")
        self.chart.tooltip.show_at(q,[(self.color(),self.name,f"{x:g}   {y:g}")])
        self.chart.update()
        return True
