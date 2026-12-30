# -*- coding: utf-8 -*-
"""等量象形柱。按数据单位划格，空位和余量均可单独读取。"""

from math import ceil, floor, isclose

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QTransform

from ..theme import T
from .axes import format_value
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink, rectangle
from .styles import _number, _color
from .template_layers import marker, check_symbol


def _amounts(opt):
    step = _number(opt.get("symbolUnit",1),"symbolUnit")
    if not step:
        raise ValueError("symbolUnit 每格容量必须为正")
    for i,row in enumerate(rows(opt.get("data",[]))):
        if not isinstance(row,dict):
            row = dict(value=row)
        maximum = _number(row.get("capacity",opt.get("capacity")),"capacity")
        value = _number(row.get("value"),f"data[{i}].value")
        if value>maximum or maximum/step>4096:
            raise ValueError(f"data[{i}] 超出总量或每列 4096 格的上限")
        yield i,row,step,maximum,value


@mode("pictorialBar","capacity")
class Capacity(Layer):
    @staticmethod
    def validate(opt,option):
        check_symbol(opt.get("symbol","rect"))
        for k in ("symbolMargin","barWidth"):
            if k in opt:
                _number(opt[k],k)
        if "emptyColor" in opt:
            _color(opt["emptyColor"],"emptyColor")
        for _ in _amounts(opt):
            pass

    @staticmethod
    def bounds(opt):
        return [[i,maximum] for i,_,_,maximum,_ in _amounts(opt)] + [[0,0.]]

    @staticmethod
    def category_count(opt):
        return len(opt.get("data",[]))

    def build(self,g):
        c = self._coord
        horizontal = c._horizontal_bars
        p = g.plot
        cat,val = (c.y_axis,c.x_axis) if horizontal else (c.x_axis,c.y_axis)
        rng = (p.top(),p.bottom()) if horizontal else (p.left(),p.right())
        axis = (p.left(),p.right()) if horizontal else (p.bottom(),p.top())
        band = cat.band_width(*rng)
        width = min(band*.85,self.opt.get("barWidth",band*.63))
        style = self.opt.get("itemStyle") or {}
        fill = ink(style.get("color"),self.color(),style.get("opacity",1.))
        bg = ink(self.opt.get("emptyColor"),T("color.bg.muted"))
        origin = val.map(0.,*axis)
        kind = self.opt.get("symbol","rect")
        def box(start,end):
            if horizontal:
                return QRectF(min(start,end),mid-width*.5,abs(end-start),width)
            return QRectF(mid-width*.5,min(start,end),width,abs(end-start))
        for i,row,step,maximum,value in _amounts(self.opt):
            x = row.get("x",i)
            mid = cat.map(x,*rng)
            limit = val.map(maximum,*axis)
            bounds = box(origin,limit)
            if not p.intersects(bounds):
                continue
            def slots(measure):
                number = measure/step
                return round(number) if isclose(number,round(number),rel_tol=1e-12) else number
            count = ceil(slots(maximum))
            used = slots(value)
            for k in range(count):
                low,high = k*step,min(maximum,(k+1)*step)
                start,end = val.map(low,*axis),val.map(high,*axis)
                gap = min(self.opt.get("symbolMargin",2.)*.5,abs(end-start)*.23)
                sign = 1. if end>start else -1.
                a,b = start+sign*gap,end-sign*gap
                rect = box(a,b)
                if not p.intersects(rect):
                    continue
                if kind=="rect":
                    path = rectangle(rect,min(style.get("radius",2.),rect.width()*.4,rect.height()*.4))
                else:
                    transform = QTransform()
                    transform.translate(rect.center().x(),rect.center().y())
                    transform.scale(rect.width(),rect.height())
                    path = transform.map(marker(QPointF(),1.,kind))
                if value<high:
                    g.shape(path,bg)
                if value>low:
                    if value<high:
                        partial = a+(b-a)*((value-low)/(high-low))
                        path = path.intersected(rectangle(box(a,partial)))
                    g.shape(path,fill)
            label = cat.categories[cat.local_index(x)] if (cat.type=="category" and
                      0<=cat.local_index(x)<len(cat.categories)) else str(x)
            self.hit(bounds,i,value,bounds.intersected(p).center(),name=str(row.get("name",label)),x=x,color=fill,
                     capacity=maximum,symbolUnit=step,used=value,available=maximum-value,
                     filledSlots=floor(used),emptySlots=max(0,count-ceil(used)),
                     remainder=(used-floor(used))*step,slotCount=count)

    def tooltip_value(self,hit):
        used = self.opt.get("usedLabel","")
        free = self.opt.get("availableLabel","")
        return f'{used}{format_value(hit["used"])} / {format_value(hit["capacity"])}    {free}{format_value(hit["available"])}'
