# -*- coding: utf-8 -*-
"""直角坐标航线的曲线、方向标记及按弧长移动的亮点。"""

from math import hypot, isfinite

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QFontMetricsF

from ..theme import T
from ._utils import ON_FILL_WHITE, dist_point_segment, to_float
from .axes import chart_font
from .primitives import ink, path_of


def data_clock(chart, effect):
    """只在显式预设下让宿主通过数据行驱动特效，旧计时器语义不变。"""
    from .styles import preset
    return effect.get("clock") == "data" and bool(preset(chart._option))


def layout(r, c):
    style = r.opt.get("lineStyle") or {}
    bend = to_float(style.get("curveness"))
    for index, item in enumerate(r.data_view()):
        if not isinstance(item,dict):
            continue
        coords = item.get("coords")
        if not isinstance(coords,(list,tuple)) or len(coords)<2:
            continue
        try:
            points = [c.map_point(p[0],p[1]) for p in coords]
        except (TypeError,ValueError,OverflowError,KeyError,IndexError):
            continue
        if not all(isfinite(p.x()) and isfinite(p.y()) for p in points):
            continue
        path = r._curve_path(*points,bend) if len(points)==2 else path_of(points)
        if path.isEmpty():
            continue
        path.setCachingEnabled(True)
        if path.length()<=0:
            continue
        flat = list(path.toSubpathPolygons()[0]) if len(points)==2 and bend else points
        r._segments.append(dict(p0=points[0],p1=points[-1],index=index,
                                name=str(item.get("name") or ""),value=item.get("value"),
                                id=item.get("id", index),phase=to_float(item.get("phase")),
                                coords=(tuple(coords[0][:2]),tuple(coords[-1][:2])),
                                path=path,points=flat,bounds=path.boundingRect()))


def at(segment, progress):
    path = segment["path"]
    return path.pointAtPercent(path.percentAtLength(progress*path.length()))


def hit(r, pos):
    if not r.chart.coord_for(r.opt).plot.contains(pos):
        return
    width = to_float((r.opt.get("lineStyle") or {}).get("width"),2.)
    nearest = max(8., width/2)
    found = None
    for segment in r._segments:
        points = segment["points"]
        if not segment["bounds"].adjusted(-nearest,-nearest,nearest,nearest).contains(pos):
            continue
        dist = min(dist_point_segment(pos,a,b) for a,b in zip(points,points[1:]))
        if dist <= nearest:
            nearest = dist
            found = dict(name=segment["name"] or r.name, value=segment["value"],
                         series=r.name, dataIndex=segment["index"], id=segment["id"],
                         coords=segment["coords"])
    return found


def _end(g, point, other, symbol, size, color):
    if symbol == "none" or size <= 0:
        return
    if symbol != "arrow":
        from .template_layers import marker
        g.shape(marker(point,size,symbol),fill=color)
        return
    dx,dy = point.x()-other.x(),point.y()-other.y()
    length = hypot(dx,dy)
    if length > 0.:
        v = QPointF(dx,dy)*(size/length)
        normal = QPointF(-v.y(),v.x())*.46
        g.shape(path_of((point,point-v+normal,point-v*.72,point-v-normal),True),fill=color)


def _pair(value):
    return value if isinstance(value,(list,tuple)) else (value,value)


def geometry(g,r,t):
    style = dict(r.opt.get("lineStyle") or {})
    thickness = style.get("width",2.)
    style["opacity"] = style.get("opacity",1.)*t
    base = r.color()
    color = ink(style.get("color"),base,style["opacity"])
    effect = r._effect_opt()
    manual = effect.get("clock")=="data"
    symbols = _pair(r.opt.get("symbol","circle"))
    sizes = _pair(r.opt.get("symbolSize",5.))
    labels = r.opt.get("endLabel") or {}
    used = []
    for seg in r._segments:
        if style.get("type","solid")=="solid":
            if thickness>0.:
                g.shape(seg["path"],stroke=color,width=thickness,
                        cap=style.get("cap","round"),join=style.get("join","round"))
        else:
            g.polyline(seg["points"],style,base)
    for i,seg in enumerate(r._segments):
        points = seg["points"]
        _end(g,points[0],points[1],symbols[0],sizes[0],color)
        _end(g,points[-1],points[-2],symbols[1],sizes[1],color)
        if effect.get("show") and t>.5:
            phase = seg["phase"] if manual else r._phase+i/len(r._segments)
            pt = at(seg,phase%1.)
            size = to_float(effect.get("symbolSize"),6.)
            light = ink(effect.get("color"),ON_FILL_WHITE)
            if size>0.:
                g.dot(pt,size,ink(color,opacity=.32))
                g.dot(pt,size*.5,light,color,max(1.,thickness*.55))
        if labels.get("show") and seg["name"] and g.plot.contains(seg["p1"]):
            fm = QFontMetricsF(chart_font(T("font.xs")))
            w,h = fm.horizontalAdvance(seg["name"])+8.,fm.height()+4.
            pad = max(5.,sizes[1]*.55)
            for sx,sy in ((-w*.5,-h-pad),(-w*.5,pad),(pad,-h*.5),(-pad-w,-h*.5)):
                rect = QRectF(seg["p1"].x()+sx,seg["p1"].y()+sy,w,h)
                if g.plot.contains(rect) and not any(rect.intersects(old) for old in used):
                    used.append(rect)
                    g.box(rect,ink(labels.get("background"),T("color.bg.elevated"),.94),radius=3.)
                    g.label(rect,seg["name"],ink(labels.get("color"),color))
                    break
