# -*- coding: utf-8 -*-
"""旧系列显式选择的新图形。Canvas 和导出的 QPainter 共用逻辑像素几何。"""

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath

from ..theme import T
from ..tokens import LIGHT
from ._utils import ON_FILL_WHITE, to_float
from .axes import GridCoord, chart_font, format_value
from .primitives import Geometry, ink, paint_fill, rectangle
from .styles import preset


def enabled(r):
    """只有自带系列且显式选用预设和相关字段才走此绘制路径。"""
    from .extensions import native
    from .core import SERIES_REGISTRY
    kind = r.opt.get("type","line")
    if (not preset(r.chart._option) or not native(kind) or type(r) is not SERIES_REGISTRY[kind]
            or not isinstance(r.chart.coord_for(r.opt), GridCoord)):
        return False
    item = r.chart._option["series"][r._series_index]
    opts = [item] + [item[key] for key in ("select","blur","emphasis") if isinstance(item.get(key),dict)]
    if kind in ("bar","pictorialBar"):
        return any("itemStyle" in opt or (opt.get("label") or {}).get("show") for opt in opts)
    return False


def geometry(r,progress):
    c = r.chart.coord_for(r.opt)
    g = Geometry(c.plot)
    kind = r.opt.get("type","line")
    if kind in ("bar","pictorialBar"):
        _bars(g,r,c,progress)
    return g


def _cap(rect,radius,horizontal,forward):
    """自由端两角取圆角，基线两角与同组的相邻柱严丝合缝。"""
    radius = min(radius,rect.width()*.5,rect.height()*.5)
    if radius<=0:
        return rectangle(rect)
    x,y = rect.left(),rect.top()
    w,h = rect.width(),rect.height()
    length,span = (w,h) if horizontal else (h,w)

    def at(a,b):
        a = a if forward else length-a
        return QPointF(x+a,y+b) if horizontal else QPointF(x+b,y+a)

    path = QPainterPath(at(0,0))
    path.lineTo(at(length-radius,0))
    path.quadTo(at(length,0),at(length,radius))
    path.lineTo(at(length,span-radius))
    path.quadTo(at(length,span),at(length-radius,span))
    path.lineTo(at(0,span))
    path.closeSubpath()
    return path


def _interior(r,c):
    """逐行判定同一堆叠是否还有可见的同号柱。"""
    stack = r.opt.get("stack")
    inside = set()
    if stack and r.opt.get("type")=="bar":
        for other in r.chart.series_renderers:
            if (other.visible and other._series_index>r._series_index
                    and other.opt.get("type")=="bar" and other.opt.get("stack")==stack
                    and r.chart.coord_for(other.opt) is c):
                inside.update((b["index"],b["y"]>0) for b in getattr(other,"_bars",()) if b["y"])
    return inside


def _pictograms(r,horizontal,start,end,center,plot):
    sw,sh = r._symbol_size()
    unit = sw if horizontal else sh
    length = abs(end-start)
    repeat = r.opt.get("symbolRepeat",False)
    if repeat is True:
        count = max(1,int(length//unit))
    else:
        count = max(1,min(int(length)+1,int(to_float(repeat,1)))) if repeat else 1
    step = length/count
    kind = r.opt.get("symbol")
    first,last = (plot.left(),plot.right()) if horizontal else (plot.top(),plot.bottom())
    lo,hi = sorted(((first-start)/(end-start),(last-start)/(end-start)))
    indices = range(max(0,int(lo*count)-1),min(count,int(hi*count)+2)) if repeat else (0,)
    for i in indices:
        distance = (i+.5)*step if repeat else length-min(unit,length)*.5
        pos = start+(distance if end>=start else -distance)
        x,y = (pos,center) if horizontal else (center,pos)
        w,h = (min(sw,step),sh) if horizontal else (sw,min(sh,step))
        box = QRectF(x-w*.5,y-h*.5,w,h)
        if kind in ("circle","pin"):
            path = QPainterPath()
            if kind=="circle":
                path.addEllipse(box)
            else:
                path.addEllipse(QRectF(box.x(),box.y(),w,h*.74))
                path.moveTo(x-w*.31,y)
                path.lineTo(x,box.bottom())
                path.lineTo(x+w*.31,y)
                path.closeSubpath()
            yield path
        else:
            yield rectangle(box,min(2.,h*.5,w*.5))


def _contrast(fill):
    """按合成后的底色选择亮字或深字，避免暗主题中浅柱叠浅字。"""
    def luminance(rgb):
        def channel(c):
            return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
        return sum(channel(c)*weight for c,weight in zip(rgb,(.2126,.7152,.0722)))
    bg = QColor(T("color.bg.base")).getRgbF()
    f = fill.alphaF()
    y = luminance(a*f+b*(1-f) for a,b in zip(fill.getRgbF(),bg))+.05
    dark = LIGHT["color.text.primary"]
    return dark if y/(luminance(QColor(dark).getRgbF())+.05)>=1.05/y else ON_FILL_WHITE


def _bar_text(g,r,bar,rect,fill):
    style = r.opt.get("label") or {}
    if not style.get("show"):
        return
    data = r.data_view()[bar["index"]]
    if isinstance(data,dict) and data.get("percent") is not None:
        if abs(data["percent"])<style.get("minPercent",0):
            return
        text = f'{data["percent"]:.0f}%'
    else:
        text = format_value(data.get("rawValue",bar["y"]) if isinstance(data,dict) else bar["y"])
    metrics = QFontMetricsF(chart_font(T("font.xs")))
    area = rect.intersected(g.plot)
    if metrics.horizontalAdvance(text)+6<=area.width() and metrics.height()+2<=area.height():
        base = fill if isinstance(fill,QColor) else r.color()
        color = _contrast(base)
        g.label(area,text,ink(style.get("color"),color))


def _bars(g,r,c,t):
    horizontal = r._horizontal
    value_axis = c.x_axis if horizontal else c.y_axis
    ends = (c.plot.left(),c.plot.right()) if horizontal else (c.plot.bottom(),c.plot.top())
    style = r.opt.get("itemStyle") or {}
    edge = ink(style.get("borderColor"),r.color(),style.get("opacity",1.))
    border = style.get("borderWidth",0.)
    outer = _interior(r,c)
    for b in r._bars:
        v = r._animated_value(b,t)
        start = value_axis.map(b["v0"],*ends)
        end = value_axis.map(b["v0"]+v,*ends)
        a,breadth = b["center"]-b["w"]*.5,b["w"]
        length = abs(start-end)
        rect = (QRectF(min(start,end),a,length,breadth) if horizontal
                else QRectF(a,min(start,end),breadth,length))
        if length<=0 or not rect.intersects(g.plot):
            continue
        color = style.get("positiveColor" if v>0 else "negativeColor")
        fill = ink(color,opacity=style.get("opacity",1.)) if color else paint_fill(style,r.color())
        if r.opt.get("type")=="pictorialBar":
            for path in _pictograms(r,horizontal,start,end,b["center"],g.plot):
                g.shape(path,fill,edge,border)
        else:
            radius = 0 if (b["index"],b["y"]>0) in outer else style.get("radius",b["radius"])
            g.shape(_cap(rect,radius,horizontal,end>=start),fill,edge,border)
        _bar_text(g,r,b,rect,fill)
