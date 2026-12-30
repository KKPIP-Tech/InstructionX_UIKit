# -*- coding: utf-8 -*-
"""从实际色带反查值，在提示层描边，不改变底图与选区。"""

from math import isfinite
from numbers import Real

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainterPath

from ..theme import T
from .readout import render


def _outline(layers, low, high):
    """仅对以本色带着色的可见单元绘制轮廓。"""
    from .components import MapSeriesRenderer
    from .series_cartesian import HeatmapSeriesRenderer

    def matches(value):
        return isinstance(value, Real) and isfinite(value) and low <= value <= high

    path = QPainterPath()
    count = 0
    for layer in layers:
        if not layer.visible:
            continue
        if type(layer) is HeatmapSeriesRenderer:
            c = layer.chart.coord_for(layer.opt)
            plot = getattr(c, "plot", None)
            for cell in layer._cells:
                if matches(cell["value"]):
                    box = cell["rect"]
                    if plot is not None and not layer._calendar:
                        box = box.intersected(plot)
                    if not box.isEmpty():
                        path.addRect(box)
                        count += 1
        elif type(layer) is MapSeriesRenderer:
            values = layer._value_map()
            for name, poly in layer._polys:
                if matches(values.get(name)):
                    path.addPolygon(poly)
                    path.closeSubpath()
                    count += 1
    return path, count


def _show(chart, pos, rect, color, text, layers, bounds, name=""):
    path, count = _outline(layers,*bounds)
    path.addRect(rect)
    rows = [(color, name, text)]
    if count:
        rows.append((None, "", "n = "+str(count)))
    chart.tooltip._show_hover(pos, rows, crosshair=False)
    chart.tooltip._outline = path
    return True


def hover_scale(chart, pos):
    from .interact import VisualMapComponent
    for comp in chart._components:
        if type(comp) is not VisualMapComponent or not comp._bar.contains(pos):
            continue
        vertical = comp.orient == "vertical"
        bar = comp._bar
        size = bar.height() if vertical else bar.width()
        u = (bar.bottom()-pos.y()) if vertical else (pos.x()-bar.left())
        a, b = max(0.,u-5.), min(size,u+5.)
        lo, hi = comp.min, comp.max
        start, end = lo+(hi-lo)*a/size, lo+(hi-lo)*b/size
        at = lo+(hi-lo)*u/size
        rect = (QRectF(bar.left()-1,bar.bottom()-b,bar.width()+2,b-a) if vertical
                else QRectF(bar.left()+a,bar.top()-1,b-a,bar.height()+2))
        layers = [r for r in chart._series if r.visible and r.opt.get("type") in ("heatmap","map")
                  and not hasattr(r, "_cell_scale")]
        fmt = dict(chart.tooltip.opt.get("valueFormat") or {})
        if len(layers) == 1:
            fmt.setdefault("unit",layers[0].opt.get("unit") or "")
        text = render([start,end],fmt,interval=True)
        return _show(chart,pos,rect,comp.map_color(at),text,layers,(start,end))

    for layer in chart._series:
        band = getattr(layer, "_scale_band", None)
        if not layer.visible or band is None or not band.contains(pos):
            continue
        from .intensity import scale_rect
        scale = (getattr(layer, "_cell_scale", None) or getattr(layer, "_scatter_scale", None)
                 or getattr(layer, "_readout_scale", None))
        if scale is None:
            continue
        c = chart.coord_for(layer.opt)
        plot = getattr(layer, "_cell_rect", None) or getattr(c, "plot", None)
        if plot is None:
            plot = layer._geometry.plot
        bar = scale_rect(plot,band,scale)[0]
        if not bar.contains(pos):
            continue
        lo, hi = scale.domain
        u = (bar.bottom()-pos.y()) / bar.height()

        def value(t):
            return lo*(hi/lo)**t if scale.mode == "log" else lo+(hi-lo)*t

        at = value(u)
        delta = 5./bar.height()
        low, high = value(max(0.,u-delta)), value(min(1.,u+delta))
        tick = QRectF(bar.left()-1,pos.y()-1,bar.width()+2,2)
        fmt = {"_source":True,"_significant":6,"unit":scale.unit or ""}
        text = render(at,fmt)
        return _show(chart,pos,tick,scale.color(at),text,[layer],(low,high),layer.name)
    return False


def outlines(tooltip):
    if tooltip._outline is not None:
        for width, token in ((3.5, "color.bg.elevated"), (1.5, "color.text.primary")):
            yield tooltip._outline, QColor(T(token)), width
