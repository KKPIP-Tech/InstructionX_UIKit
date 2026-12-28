# -*- coding: utf-8 -*-
"""三维数据的轴标、色标和选中态。软件参考独立绘制，不能计作 GPU 成绩。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QRect, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPolygonF, QRegion
from .callouts import callouts
from .grid import axis_layout, guide_edges
from PySide6.QtWidgets import QWidget

from ...theme import T
from ..axes import chart_font
from .legends import area_key, sizes, color_key, caption


def draw_symbol(painter, center, diameter, symbol):
    r = diameter*.5
    x,y = center.x(),center.y()
    if symbol=="square":
        painter.drawRect(QRectF(x-r,y-r,diameter,diameter))
    elif symbol=="diamond":
        painter.drawPolygon(QPolygonF([QPointF(x-r,y),QPointF(x,y-r),
                                      QPointF(x+r,y),QPointF(x,y+r)]))
    else:
        painter.drawEllipse(center,r,r)


def reference(painter, projection, batches):
    """按图元中心排序的兼容参考，用于无图形设备和离屏文档。"""
    groups = []
    sections = []
    for _, batch in batches:
        if "slice" in batch.meta:
            sections.append(batch.meta["slice"])
            continue
        projected = projection.project(batch.vertices)
        width = np.broadcast_to(batch.width, (len(projected),))
        colors = batch.colors
        if colors.ndim == 3:
            colors = colors.mean(axis=1)
        for row, color, w in zip(projected, colors, width):
            if np.isfinite(row).all() and w > 0 and color[-1] > 0:
                groups.append((float(row[:, 2].mean()), row, color, w, batch.meta.get("symbol")))
    painter.save()
    painter.setClipRect(projection.plot)
    for _, row, rgba, width, symbol in sorted(groups, key=lambda entry: entry[0]):
        color = QColor.fromRgbF(*np.clip(rgba, 0, 1))
        points = [QPointF(x, y) for x, y, _ in row]
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)
        if len(points) == 1:
            draw_symbol(painter,points[0],width,symbol)
        elif len(points) == 2:
            painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(*points)
        else:
            painter.drawPolygon(QPolygonF(points))
    if sections:
        from .slices import draw_sections
        draw_sections(painter, projection, sections)
    painter.restore()


def annotations(p, owner):
    option = owner._option
    grid = option.get("grid3D", {})
    q = owner.projection()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setFont(chart_font(T("font.xs")))
    p.setPen(QColor(T("color.text.primary")))
    labels, ticks = axis_layout(owner,q,QFontMetricsF(p.font()))
    secondary = QColor(T("color.text.secondary"))
    primary = QColor(T("color.text.primary"))
    if q.p:
        p.save()
        p.setClipRect(q.plot)
        p.setPen(QPen(QColor(T("color.border")),1))
        for a,b in guide_edges(owner,q):
            p.drawLine(QPointF(*a),QPointF(*b))
        p.restore()
    p.setPen(QPen(secondary,1))
    for a,b in ticks:
        p.drawLine(QPointF(*a),QPointF(*b))
    for _,name,text,r in labels:
        p.setPen(primary if name else secondary)
        p.drawText(r,Qt.AlignCenter,text)
    p.setPen(primary)
    title = option.get("title", {})
    text = title.get("text") if isinstance(title, dict) else title
    if text:
        p.setFont(chart_font(T("font.sm")))
        caption(p,owner,[str(text)],title=True)
        p.setFont(chart_font(T("font.xs")))
    if owner._has_scale():
        color_key(p,owner)
    selected, notes = callouts(owner, q, QFontMetricsF(p.font()), labels)
    sizes(p,area_key(owner,q,QFontMetricsF(p.font()),labels,notes),draw_symbol)
    for rect, label in notes:
        p.fillRect(rect, QColor(T("color.bg.elevated")))
        p.drawText(rect, Qt.AlignCenter, label)
    from .selection import selection_overlay
    selection_overlay(owner,p,q)
    lines = [str(grid.get("unit", ""))]
    for obj in owner._visible():
        if obj.meta.get("legend"):
            lines.append(str(obj.meta["legend"]))
    if owner._selected is not None:
        hit = owner._selected
        if selected is not None:
            p.save()
            p.setClipRect(q.plot)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T("color.primary")), 2))
            p.drawEllipse(selected, 8, 8)
            p.restore()
            coords = ", ".join(f"{v:.5g}" for v in hit.get("original",hit["world"]))
            lines.append(f"{hit['series']}  ({coords})")
    p.setPen(QColor(T("color.text.secondary")))
    caption(p,owner,lines)
    p.restore()


def stable_annotations(owner, previous):
    """可用已有背板时，轴标、图例和色带保持原状。"""
    damage = annotation_damage(owner,previous)
    return damage is not None and damage.isEmpty()


def annotation_damage(owner, previous):
    """空区域复用背板。只有页脚读数或色标变化时，限制重绘范围。None 请求完整布局。"""
    damage = QRegion()
    if len(previous)!=len(owner._objects):
        return None
    for a,b in zip(previous,owner._objects):
        if not owner._option["series"][b.index].get("visible",True):
            continue
        if a.meta.get("labels") or b.meta.get("labels") or bool(a.batches)!=bool(b.batches):
            return None
        if any(a.meta.get(k)!=b.meta.get(k) for k in ("axisTransform","areaLegend")):
            return None
        old,new = a.meta.get("legend"),b.meta.get("legend")
        if bool(old)!=bool(new):
            return None
        if old!=new:
            damage |= QRect(0,owner.height()-36,owner.width(),36)
        s,t = a.scale,b.scale
        if (s is None)!=(t is None):
            return None
        if s is not t and (s.mode!=t.mode or s.unit!=t.unit or tuple(s.domain)!=tuple(t.domain)
                           or not np.array_equal(s.lut,t.lut)):
            if owner._has_scale():
                damage |= QRect(owner.width()-88,0,88,owner.height())
    return damage


class Overlay(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            annotations(painter, self.parentWidget())
        finally:
            painter.end()
