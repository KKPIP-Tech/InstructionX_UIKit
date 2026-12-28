# -*- coding: utf-8 -*-
"""宿主提供的五数概括、样本量与异常点。箱体比较保留每组统计值。"""

from math import isfinite
from numbers import Integral, Real

from PySide6.QtCore import QPointF, QRectF

from .frames import rows
from .primitives import ink
from .template_layers import check_symbol, marker


def validate(opt,path):
    from .styles import _number, _check
    style = opt.get("outlierStyle") or {}
    _check(style,path+".outlierStyle","boxplot")
    check_symbol(style.get("symbol","circle"))
    if "symbolSize" in style:
        _number(style["symbolSize"],path+".outlierStyle.symbolSize")
    for field in ("countLabel","approximationLabel"):
        if field in opt and not isinstance(opt[field],str):
            raise ValueError(f"{path}.{field} 需要字符串")
    for i,row in enumerate(rows(opt.get("data",[]))):
        meta = row if isinstance(row,dict) else {}
        value = meta.get("value",row)
        if value is None:
            if len(meta.get("outliers",())):
                raise ValueError(f"{path}.data[{i}] 缺少五数概括")
            continue
        if (len(value)!=5 or not all(isinstance(x,Real) and isfinite(x) for x in value)
                or any(a>b for a,b in zip(value,value[1:]))):
            raise ValueError(f"{path}.data[{i}] 需要由低到高的五个有限数")
        count = meta.get("count")
        if count is not None and (isinstance(count,bool) or not isinstance(count,Integral) or count<=0):
            raise ValueError(f"{path}.data[{i}].count 需要正整数")
        if "approximate" in meta and type(meta["approximate"]) is not bool:
            raise ValueError(f"{path}.data[{i}].approximate 需要布尔值")
        points = meta.get("outliers",())
        if not all(isinstance(x,Real) and isfinite(x) for x in rows(points)):
            raise ValueError(f"{path}.data[{i}].outliers 需要有限数列表")


def extent(data):
    """仅用于显式样式；常规量程仍由原来的五数规则决定。"""
    lower = upper = None
    for row in rows(data):
        if isinstance(row,dict):
            for x in row.get("outliers",()):
                lower = x if lower is None else min(lower,x)
                upper = x if upper is None else max(upper,x)
    return None if lower is None else (lower,upper)


def _y(c,y):
    return c.y_axis.map(y,c.plot.bottom(),c.plot.top())


def draw(g,r,c,t):
    item,median,whisker,points = (r.opt.get(k) or {} for k in
                                     ("itemStyle","medianLineStyle","whiskerStyle","outlierStyle"))
    primary = r.color()
    edge = ink(item.get("borderColor"),primary)
    fill = ink(item.get("color"),primary,item.get("opacity",.22))
    line = {"width":1.2,**whisker}
    mark = {"width":2.,**median}
    for group in r._items:
        x,w = group["cx"],group["w"]
        _,q1,_,q3,_ = group["vals"]
        base = (q1+q3)*.5
        a,b,m,d,e = (_y(c,base+t*(v-base)) for v in group["vals"])
        for u,v in ((a,b),(d,e)):
            g.polyline([QPointF(x,u),QPointF(x,v)],line,edge)
            g.polyline([QPointF(x-w*.25,u),QPointF(x+w*.25,u)],line,edge)
        box = QRectF(x-w*.5, min(b,d), w, max(1.,abs(b-d)))
        g.box(box,fill,edge,item.get("borderWidth",1.4),item.get("radius",0.))
        g.polyline([QPointF(x-w*.5,m),QPointF(x+w*.5,m)],mark,edge)
        diameter = points.get("symbolSize",7.)
        if diameter>0:
            for val in group["meta"].get("outliers",()):
                center = QPointF(x,_y(c,base+t*(val-base)))
                g.shape(marker(center,diameter,points.get("symbol","circle")),
                        ink(points.get("color"),primary,points.get("opacity",.35)),
                        ink(points.get("borderColor"),edge),points.get("borderWidth",1.))


def info(r,c,group):
    from .series_cartesian import _axis_label
    meta = group["meta"]
    i = group["index"]
    pos = QPointF(group["cx"],_y(c,group["vals"][2]))
    return dict(name=meta.get("name") or _axis_label(c.x_axis,i),series=r.name,dataIndex=i,
                value=list(group["vals"]),x=i,pos=pos,count=meta.get("count"),
                approximate=meta.get("approximate",False),outliers=list(meta.get("outliers",())))


def hit(r,c,pos):
    if not c.plot.contains(pos):
        return None
    radius = (r.opt.get("outlierStyle") or {}).get("symbolSize",7.)*.5
    found = None
    nearest = float("inf")
    for group in r._items:
        dx = abs(pos.x()-group["cx"])
        if dx>max(group["w"]*.5,radius)+3:
            continue
        if radius:
            for j,value in enumerate(group["meta"].get("outliers",())):
                pt = QPointF(group["cx"],_y(c,value))
                if (pt-pos).manhattanLength()<=radius*1.42+2:
                    return dict(info(r,c,group),kind="outlier",pos=pt,outlierIndex=j,
                                value=value,summary=list(group["vals"]))
        if dx<=group["w"]*.5+3 and dx<nearest:
            low, high = _y(c,group["vals"][0]), _y(c,group["vals"][4])
            if min(low,high)-3<=pos.y()<=max(low,high)+3:
                found,nearest = group,dx
    if found is not None:
        return info(r,c,found)
