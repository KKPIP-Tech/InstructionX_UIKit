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
            self.hit(ellipse(pos,max(4,size*.5)), i, y, pos, x=x, rawValue=meta.get("rawValue", [x,y]),
                     **meta.get("details",{}))

    @staticmethod
    def tooltip_value(hit):
        text = f"{hit['x']:.5g}   {hit['value']:.5g}"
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
            self.hit(rectangle(area), i, value if valid else None, pos, valid=bool(valid), cell=[x,y],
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
