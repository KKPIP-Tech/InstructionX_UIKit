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
    if (r.opt.get("chartMode") or not preset(r.chart._option) or not native(kind) or type(r) is not SERIES_REGISTRY[kind]):
        return False
    if kind in ("heatmap","map"):
        return r.opt.get("colorScale") is not None
    if not isinstance(r.chart.coord_for(r.opt), GridCoord):
        return False
    item = r.chart._option["series"][r._series_index]
    opts = [item] + [item[key] for key in ("select","blur","emphasis") if isinstance(item.get(key),dict)]
    if kind=="line":
        return any("symbol" in opt or "endLabel" in opt or "itemStyle" in opt or
                   any(k in (opt.get("lineStyle") or {}) for k in ("thresholds","opacity","cap","join"))
                   or (opt.get("lineStyle") or {}).get("width")==0
                   or isinstance(opt.get("areaStyle"),dict) and "gradient" in opt["areaStyle"]
                   for opt in opts)
    if kind in ("candlestick","boxplot"):
        return True
    if kind=="lines":
        return (any("symbol" in opt or "endLabel" in opt or "symbolSize" in opt or
                    any(k in (opt.get("lineStyle") or {}) for k in ("opacity","cap","join","type"))
                    for opt in opts) or r._effect_opt().get("clock")=="data" or item.get("polyline") is True)
    if kind in ("scatter","effectScatter"):
        return any(any(k in opt for k in ("symbol","itemStyle","colorScale")) for opt in opts) or \
            any(k in (item.get("rippleEffect") or {}) for k in ("indices","clock","strength","static"))
    if kind in ("bar","pictorialBar"):
        return any("itemStyle" in opt or (opt.get("label") or {}).get("show") for opt in opts)
    return False


def geometry(r,progress):
    if r.opt.get("type") in ("heatmap","map"):
        from .cells import draw
        return draw(r,progress)
    c = r.chart.coord_for(r.opt)
    g = Geometry(c.plot)
    kind = r.opt.get("type","line")
    if kind in ("bar","pictorialBar"):
        _bars(g,r,c,progress)
    elif kind in ("scatter","effectScatter"):
        _scatter(g,r,c,progress)
    elif kind=="boxplot":
        from .boxes import draw
        draw(g,r,c,progress)
    elif kind=="candlestick":
        from .financial import candle
        for part in r._items:
            candle(g,c,part,r.opt,progress)
    elif kind=="line":
        _line(g,r,c,progress)
    elif kind=="lines":
        from .routes import geometry as routes
        routes(g,r,progress)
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


def symbol_path(kind,pt,radius):
    """给散点、折线和异常点共用等外接尺寸的标记。"""
    from .template_layers import marker
    return marker(pt,2*radius,kind)


def _scatter(g,r,c,progress):
    from .intensity import draw_scale
    style = r.opt.get("itemStyle") or {}
    symbol = r.opt.get("symbol","circle")
    opacity = style.get("opacity",1.)
    border = style.get("borderWidth",1.)
    size = r.opt.get("symbolSize")
    if isinstance(size,(int,float)) and size==0:
        return
    ripple = r.opt.get("rippleEffect") or {}
    rows = r.data_view() if ripple.get("clock")=="data" else ()
    focus = ripple.get("indices")
    focus = None if focus is None else set(focus)
    primary = r.color()
    for dot in r._dots:
        p,i = dot["pt"],dot["index"]
        radius = dot["r"]*progress
        if radius<=0:
            continue
        base = dot.get("color",primary)
        if not base.alpha():
            continue
        if r._aggregated:
            import math
            alpha = min(1.,(90+12*int(math.log2(max(1,dot["count"]))))/255)
            g.box(QRectF(p.x()-1,p.y()-1,2.,2.),ink(base,opacity=opacity*alpha))
            continue
        edge = ink(style.get("borderColor"),base,opacity)
        fill = ink(base,opacity=style.get("opacity",.76))
        g.shape(symbol_path(symbol,p,radius),fill,edge,border)
        if hasattr(r,"_phase") and (focus is None or i in focus):
            phase = r._phase
            if i<len(rows) and isinstance(rows[i],dict):
                phase = to_float(rows[i].get("phase"))%1.
            static = ripple.get("static",False)
            strength = ripple.get("strength",.55)
            spread = max(dot["r"],3.)*(1+(1. if static else phase)*(r._scale-1.))
            alpha = strength*(1. if static else 1.-phase)*opacity
            if alpha>0:
                g.shape(symbol_path(symbol,p,spread),stroke=ink(base,opacity=alpha),width=1.6)
    if getattr(r,"_scale_band",None) and getattr(r,"_scatter_scale",None):
        draw_scale(g,r._scale_band,r._scatter_scale)


class DotIndex:
    """按屏幕网格索引散点，保留源行号。移动和窄框选只检查相交网格。"""

    cell = 32.

    def __init__(self,r,c):
        from math import floor
        import numpy as np
        self.bins = {}
        self.max_radius = 4.
        r._scatter_scale = None
        dots = r._dots
        if r.opt.get("colorScale") is not None and dots:
            from .intensity import Scale
            dim = r.opt["colorScale"].get("dimension",1)
            rows = r.data_view()
            values = np.array([dot["value"] if dim==1 else r._third_dim(rows[dot["index"]])
                               for dot in dots],float)
            valid = np.isfinite(values)
            scale = r._scatter_scale = Scale(r.opt,values,valid,r.chart.palette(),
                                              getattr(r,"_scatter_domain",None))
            if valid.any():
                r._scatter_domain = scale.domain
            for dot,rgba in zip(dots,scale.rgba(values,valid)):
                dot["color"] = QColor(*rgba.tolist())
        for dot in dots:
            p = dot["pt"]
            if not np.isfinite(p.x()) or not np.isfinite(p.y()):
                continue
            radius = max(4.,dot["r"])
            if not c.plot.adjusted(-radius,-radius,radius,radius).contains(p):
                continue
            self.max_radius = max(self.max_radius,radius)
            key = floor(p.x()/self.cell),floor(p.y()/self.cell)
            self.bins.setdefault(key,[]).append(dot)

    def query(self,area):
        from math import floor
        x,y = floor(area.left()/self.cell),floor(area.top()/self.cell)
        u,v = floor(area.right()/self.cell),floor(area.bottom()/self.cell)
        if (u-x+1)*(v-y+1)>len(self.bins):
            for dots in self.bins.values():
                yield from dots
        else:
            for i in range(x,u+1):
                for j in range(y,v+1):
                    yield from self.bins.get((i,j),())

    def near(self,pos):
        m = self.max_radius+3.
        return self.query(QRectF(pos.x()-m,pos.y()-m,m*2,m*2))

    def within(self,r,rect):
        rows = sorted((d for d in self.query(rect) if rect.contains(d["pt"])),key=lambda d:d["index"])
        return [dict(series=r.name,dataIndex=d["index"],value=d["value"],x=d["x"],
                     pos=QPointF(d["pt"])) for d in rows]


def _pieces(points, boundaries):
    """按已经投影的阈值切开路径，交点只计算一次，跨段端点复用。"""
    if not boundaries:
        yield points,None
        return
    from bisect import bisect_right
    cuts,colors = zip(*boundaries)
    group = []
    slot = -1
    for a,b in zip(points,points[1:]):
        first,last = -a.y(),-b.y()
        start = a
        cross = [(y-first)/(last-first) for y in cuts if min(first,last)<y<max(first,last)]
        for fraction in [*sorted(cross),1.]:
            end = b if fraction==1 else a+(b-a)*fraction
            index = bisect_right(cuts,-(start.y()+end.y())*.5)
            if index!=slot:
                if group:
                    yield group,colors[slot-1] if slot else None
                group = [start]
                slot = index
            group.append(end)
            start = end
    if group:
        yield group,colors[slot-1] if slot else None


def _end_label(g,r,point,value,color):
    from .readout import value_text
    style = r.opt.get("endLabel") or {}
    if not style.get("show") or not g.plot.contains(point):
        return
    label = value_text(r.chart,r,dict(value=value))
    if style.get("showName"):
        label = f"{r.name}  {label}"
    fm = QFontMetricsF(chart_font(T("font.xs")))
    pad = 4.
    width = fm.horizontalAdvance(label)+2*pad
    height = fm.height()+pad
    limits = g.plot.adjusted(2,2,-2,-2)
    if width>limits.width() or height>limits.height():
        return
    x = min(limits.right()-width,max(limits.left(),point.x()-width-pad))
    y = point.y()-height-pad
    if y<limits.top():
        y = min(point.y()+pad,limits.bottom()-height)
    rect = QRectF(x,y,width,height)
    g.box(rect,ink(style.get("background"),T("color.bg.elevated"),.94),radius=3.)
    g.label(rect,label,ink(style.get("color"),color))


def _line(g,r,c,t):
    from math import isfinite
    points = r._animated_points(t)
    line = dict(r.opt.get("lineStyle") or {})
    line.setdefault("width",2.)
    color = ink(line.get("color"),r.color())
    symbol = r.opt.get("symbol","circle")
    size = float(r.opt.get("symbolSize",6.))
    items = r.opt.get("itemStyle") or {}
    area = r.opt.get("areaStyle")
    dot = r.opt.get("showSymbol",True)
    runs,run = [],[]
    last = None
    for i,p in enumerate(points):
        if p is None or not isfinite(p.x()) or not isfinite(p.y()):
            if run:
                runs.append(run)
                run = []
            continue
        run.append(p)
        if c.plot.contains(p):
            last = (i,p)
    if run:
        runs.append(run)
    show = sum(map(len,runs))<=512 if dot=="auto" else dot
    boundaries = [(-c.y_axis.map(val,c.plot.bottom(),c.plot.top()),col)
                  for val,col in line.get("thresholds",())]
    settings = dict(line)
    settings.pop("color",None)
    for group in runs:
        if len(group)>1:
            path,poly = r._line_path(group)
            if area or isinstance(area,dict):
                baseline = r._baseline_y(c)
                fill = QPainterPath(path)
                fill.lineTo(group[-1].x(),baseline)
                fill.lineTo(group[0].x(),baseline)
                fill.closeSubpath()
                g.shape(fill,paint_fill(area if isinstance(area,dict) else {},color,.22))
            dashed = line.get("type") in ("dashed","dotted","dash","dot")
            if not boundaries and not dashed:
                g.shape(path,stroke=ink(color,opacity=line.get("opacity",1.)),
                        width=line["width"],cap=line.get("cap","round"),join=line.get("join","round"))
            else:
                if r.opt.get("smooth") and not r.opt.get("step"):
                    poly = list(path.toSubpathPolygons()[0]) if not path.isEmpty() else group
                settings["type"] = {"dash":"dashed","dot":"dotted"}.get(line.get("type"),line.get("type"))
                for piece,shade in _pieces(poly,boundaries):
                    g.polyline(piece,settings,shade or color)
        if show and size>0:
            for p in group:
                shade = next((col for limit,col in reversed(boundaries) if -p.y()>=limit),color)
                alpha = items.get("opacity",1.)
                g.shape(symbol_path(symbol,p,size*max(.2,t)*.5),
                        ink(items.get("color"),T("color.bg.elevated"),alpha),
                        ink(items.get("borderColor"),shade,alpha),items.get("borderWidth",1.5))
    if last is not None and (r.opt.get("endLabel") or {}).get("show"):
        i,pt = last
        shade = next((col for limit,col in reversed(boundaries) if -pt.y()>=limit),color)
        _end_label(g,r,pt,r._entries[i][1],shade)
