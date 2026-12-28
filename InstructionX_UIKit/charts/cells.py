# -*- coding: utf-8 -*-
"""分区与热力格共用数值过滤、缺报颜色、原始行定位和图例。"""

from collections import OrderedDict
from collections.abc import Mapping
from math import isfinite
from numbers import Real

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF

from ..theme import T
from ._utils import to_float
from .axes import chart_font
from .frames import rows
from .intensity import Scale, draw_scale, image_of
from .primitives import Geometry, ink, path_of


def _records(opt):
    kind = opt["type"]
    prop = opt.get("nameProperty") or "name"
    calendar = opt.get("coordinateSystem")=="calendar"
    for i,row in enumerate(rows(opt.get("data",[]))):
        if kind=="map":
            if not isinstance(row,Mapping) or row.get(prop,row.get("name")) is None:
                raise ValueError(f"data[{i}] 缺少区域名称")
            name = str(row.get(prop,row.get("name")))
            value = row.get("value")
            col,level = name,None
        else:
            values = row.get("value") if isinstance(row,Mapping) else row
            if not isinstance(values,(list,tuple,np.ndarray)) or len(values)<(2 if calendar else 3):
                raise ValueError(f"data[{i}] 缺少坐标或数值")
            col,level,value = (values[0],None,values[1]) if calendar else values[:3]
        if value is not None and (not isinstance(value,Real) or isinstance(value,bool) or np.isinf(value)):
            raise ValueError(f"data[{i}] 需要数值、None 或 NaN")
        yield i,col,level,to_float(value,None)


def validate(opt,path):
    scale = opt.get("colorScale")
    if not isinstance(scale,Mapping):
        raise ValueError(f"{path}.colorScale 需要映射")
    limits = scale.get("filter")
    if limits is not None and (not isinstance(limits,(list,tuple)) or len(limits)!=2
            or not all(isinstance(x,Real) and isfinite(x) for x in limits) or limits[0]>limits[1]):
        raise ValueError(f"{path}.colorScale.filter 需要递增的一对数")
    for key in ("show","showMissing"):
        if key in scale and type(scale[key]) is not bool:
            raise ValueError(f"{path}.colorScale.{key} 需要布尔值")
    for key in ("missingColor","over","under","nonPositive"):
        if scale.get(key) is not None and not QColor(scale[key]).isValid():
            raise ValueError(f"{path}.colorScale.{key} 需要有效的颜色")
    gap = opt.get("gap",2.)
    if not isinstance(gap,Real) or not isfinite(gap) or gap<0:
        raise ValueError(f"{path}.gap 需要非负数")
    if "label" in opt and not isinstance(opt["label"],Mapping):
        raise ValueError(f"{path}.label 需要映射")
    try:
        values = np.asarray([record[3] for record in _records(opt)],float)
        Scale(opt,values,np.isfinite(values),[T("color.primary")])
    except (ValueError,TypeError) as e:
        raise ValueError(f"{path}.{e}") from e


def _colors(r,records):
    values = np.asarray([record[3] for record in records],float)
    valid = np.isfinite(values)
    options = dict(r.opt["colorScale"])
    options.setdefault("missingColor",T("color.bg.muted"))
    scale = r._cell_scale = Scale(dict(r.opt,colorScale=options),values,valid,
                                  r.chart.palette(),getattr(r,"_cell_domain",None))
    if valid.any():
        r._cell_domain = scale.domain
    limits = options.get("filter")
    colors = scale.rgba(values,valid)
    for record,color in zip(records,colors):
        value = record[3]
        if value is None:
            if not options.get("showMissing",True):
                continue
        elif limits and not limits[0]<=value<=limits[1]:
            continue
        if color[3]:
            yield record,QColor(*color.tolist())


def _identity(r,i):
    if i is None:
        return {}
    row = r.data_view()[i]
    return dict(id=row["id"]) if isinstance(row,dict) and "id" in row else {}


def heat(r,c,rect):
    from .series_cartesian import _axis_label
    r._cell_rect = QRectF(rect if r._calendar else c.plot)
    gap = float(r.opt.get("gap",2.))
    r._cell_rows = []
    if not r._calendar:
        bw = abs(c.x_axis.band_width(c.plot.left(),c.plot.right())) or 10.
        bh = abs(c.y_axis.band_width(c.plot.bottom(),c.plot.top())) or 10.
    for (i,x,y,value),color in _colors(r,list(_records(r.opt))):
        if r._calendar:
            area = c.cell_rect(x)
            name = str(x)
        else:
            pt = c.map_point(x,y)
            area = QRectF(pt.x()-bw*.5,pt.y()-bh*.5,bw,bh)
            if not c.plot.intersects(area):
                continue
            name = f"{_axis_label(c.x_axis,x)}, {_axis_label(c.y_axis,y)}"
        if area.isEmpty():
            continue
        inset = min(gap*.5,area.width()*.4,area.height()*.4)
        area.adjust(inset,inset,-inset,-inset)
        r._cells.append(dict(rect=area,value=value,index=i,label=name,color=color,x=x,y=y))
        r._cell_rows.append(i)


def info(r,cell):
    return dict(name=cell["label"],value=cell["value"],series=r.name,dataIndex=cell["index"],
                pos=cell["rect"].center(),color=QColor(cell["color"]),x=cell["x"],y=cell["y"],missing=cell["value"] is None,
                **_identity(r,cell["index"]))


def regions(r):
    data = {x:(i,value) for i,x,_,value in _records(r.opt)}
    r._cell_rect = r._rect
    r._cell_rows = []
    r._region_colors = {}
    r._region_hits = {}
    records = []
    for name,_ in r._boundaries:
        index,value = data.get(name,(None,None))
        records.append((index,name,None,value))
    polys = dict(r._boundaries)
    r._polys = []
    for (i,name,_,value),color in _colors(r,records):
        poly = polys[name]
        r._polys.append((name,poly))
        r._region_colors[name] = color
        if i is not None:
            r._cell_rows.append(i)
        r._region_hits[name] = dict(name=name,series=r.name,value=value,dataIndex=i,
                                    missing=value is None,color=QColor(color),pos=_inside(poly),**_identity(r,i))


def _inside(poly):
    """凹形区域的外接矩形中心可能在区域外，在穿过内部的水平线取最宽区间。"""
    box = poly.boundingRect()
    center = box.center()
    if poly.containsPoint(center,Qt.OddEvenFill):
        return center
    best,pos = -1.,center
    for f in (.5,.3,.7,.1,.9):
        y = box.top()+box.height()*f
        cuts = []
        prev = poly[-1]
        for p in poly:
            if (p.y()<=y)!=(prev.y()<=y):
                cuts.append(p.x()+(y-p.y())*(prev.x()-p.x())/(prev.y()-p.y()))
            prev = p
        cuts.sort()
        for a,b in zip(cuts[::2],cuts[1::2]):
            if b-a>best:
                best,pos = b-a,QPointF((a+b)*.5,y)
    return pos


def _tile(r,g,c):
    """齐整无缝网格用 32×32 的原生颜色块，命中仍按原始格子处理。"""
    if (len(r._cells)<1024 or r._calendar or r.opt.get("gap",2.)!=0
            or c.x_axis.type!="category" or c.y_axis.type!="category"):
        return False
    tiles = {}
    for cell in r._cells:
        col = c.x_axis.local_index(cell["x"])
        row = c.y_axis._band_count()-1-c.y_axis.local_index(cell["y"])
        tile = col//32,row//32
        if tile not in tiles:
            if len(tiles)>=128:
                return False
            tiles[tile] = np.zeros((32,32,4),dtype=np.uint8)
        tiles[tile][row%32,col%32] = cell["color"].getRgb()
    cache = getattr(r,"_tile_cache",None)
    if cache is None:
        cache = r._tile_cache = OrderedDict()
    dx,dy = c.plot.width()/c.x_axis._band_count(),c.plot.height()/c.y_axis._band_count()
    for (col,row),pixels in tiles.items():
        key = (col,row)
        old = cache.pop(key,None)
        if old is None or not np.array_equal(old[0],pixels):
            old = (pixels,image_of(pixels))
        cache[key] = old
        area = QRectF(c.plot.left()+32*col*dx,c.plot.top()+32*row*dy,32*dx,32*dy)
        g.texture(area,old[1])
    while len(cache)>128:
        cache.popitem(last=False)
    return True


def draw(r,t):
    from .cartesian_style import _contrast
    g = Geometry(r._cell_rect)
    item = r.opt.get("itemStyle") or {}
    edge = ink(item.get("borderColor"),T("color.border.strong"))
    label = r.opt.get("label") or {}
    opacity = item.get("opacity",1.)*t
    fm = QFontMetricsF(chart_font(T("font.xs")))
    if r.opt["type"]=="map":
        for name,poly in r._polys:
            fill = ink(r._region_colors[name],opacity=opacity)
            g.shape(path_of(list(poly),True),fill,edge,item.get("borderWidth",1.))
            if label.get("show",True):
                p = r._region_hits[name]["pos"]
                box = poly.boundingRect()
                text = fm.elidedText(name,Qt.ElideRight,max(0,int(box.width()-6)))
                w,h = fm.horizontalAdvance(text)+4,fm.height()+2
                if w<=box.width() and h<=box.height():
                    g.label(QRectF(p.x()-w*.5,p.y()-h*.5,w,h),text,_contrast(fill))
    elif not (opacity==1. and not label.get("show") and not item and _tile(r,g,r.chart.coord_for(r.opt))):
        radius = item.get("radius",2. if r._calendar else 0.)
        for cell in r._cells:
            rect = cell["rect"]
            fill = ink(cell["color"],opacity=opacity)
            g.box(rect,fill,edge,item.get("borderWidth",0.),radius)
            if label.get("show"):
                from .readout import value_text
                text = value_text(r.chart,r,info(r,cell))
                if fm.horizontalAdvance(text)+6<=rect.width() and fm.height()+2<=rect.height():
                    g.label(rect,text,_contrast(fill))
    if getattr(r,"_scale_band",None):
        draw_scale(g,r._scale_band,r._cell_scale)
    return g
