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
    """分别核对异常点、箱体、端帽和须线。密集相邻箱体取距离最近的一组。"""
    if not c.plot.contains(pos):
        return None
    from .series_cartesian import _axis_label
    styled = getattr(r, "_box_style", False)
    radius = (r.opt.get("outlierStyle") or {}).get("symbolSize",7.)*.5 if styled else 0.
    stroke = (r.opt.get("whiskerStyle") or {}).get("width",1.2) if styled else 1.2
    result = found = score = None
    nearest = float("inf")
    for group in reversed(r._items):
        dx = abs(pos.x()-group["cx"])
        half = group["w"]*.5
        if dx > max(half, radius, stroke*.5) + 3.:
            continue
        if radius:
            for j,value in enumerate(group["meta"].get("outliers",())):
                pt = QPointF(group["cx"], _y(c,value))
                gap = dx*dx + (pt.y()-pos.y())**2
                if gap <= (radius+2.)**2 and gap < nearest:
                    result = dict(info(r,c,group),kind="outlier",pos=pt,outlierIndex=j,
                                  value=value,summary=list(group["vals"]))
                    nearest = gap
        low, q1, _, q3, high = (_y(c,v) for v in group["vals"])
        y = pos.y()
        if not min(low,high)-3 <= y <= max(low,high)+3:
            continue
        gap = max(dx-half,0.)**2 + max(min(q1,q3)-y, y-max(q1,q3), 0.)**2
        if stroke > 0:
            cap = max(dx-half*.5,0.)**2 + min(abs(low-y),abs(high-y))**2
            gap = min(gap, cap, max(dx-stroke*.5,0.)**2)
        key = gap, dx
        if gap <= 9. and (score is None or key < score):
            found, score = group, key
    if result is not None or found is None:
        return result
    if styled:
        return info(r,c,found)
    return {"name": _axis_label(c.x_axis,found["x"]), "value": found["vals"],
            "series": r.name, "dataIndex": found["index"]}
