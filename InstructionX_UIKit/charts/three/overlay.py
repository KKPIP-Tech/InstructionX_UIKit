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


def annotations(p, owner, overlay=None):
    option = owner._option
    grid = option.get("grid3D", {})
    q = owner.projection()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setFont(chart_font(T("font.xs")))
    p.setPen(QColor(T("color.text.primary")))
    metrics = QFontMetricsF(p.font())
    labels, ticks = (axis_layout(owner,q,metrics) if overlay is None else overlay.axes(q,metrics))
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


def _label_area(owner, previous):
    """只覆盖移动标签的旧位置和候选新位置。遮挡和避让仍由当前帧统一判定。"""
    if (not owner._ui_active or not owner.isVisible() or owner._selected is not None
            or any(obj.meta.get("areaLegend") for obj in owner._visible())):
        return None
    q = owner.projection()
    fm = QFontMetricsF(chart_font(T("font.xs")))
    damage = QRegion()
    count = 0
    for group in (previous, owner._objects):
        for obj in group:
            if not owner._option["series"][obj.index].get("visible",True):
                continue
            labels = obj.meta.get("labels")
            if not labels:
                continue
            count += len(labels)
            # 候选过多时整层排版，不为每条文字分配独立的更新区。
            if count > 128 or not isinstance(labels,(list,tuple)):
                return None
            points,texts = zip(*labels)
            radii = obj.meta.get("labelRadii")
            for i,(x,y,_) in enumerate(q.project(points)):
                if not q.plot.contains(QPointF(x,y)):
                    continue
                width = fm.horizontalAdvance(str(texts[i]))+8.
                height = fm.height()+4.
                if radii is None:
                    dx,dy = width*.5, height*.5
                else:
                    # 四种避让位置都可能在换数时改变，包括其余文字不动的情况。
                    offset = radii[i]+4.
                    dx,dy = width+offset, height+offset
                rect = QRectF(x-dx,y-dy,2*dx,2*dy).adjusted(-3,-3,3,3)
                damage |= rect.toAlignedRect()
    return damage


def annotation_damage(owner, previous):
    """空区域复用背板。只有页脚读数或色标变化时，限制重绘范围。None 请求完整布局。"""
    damage = QRegion()
    moving = False
    if len(previous)!=len(owner._objects):
        return None
    for a,b in zip(previous,owner._objects):
        if not owner._option["series"][b.index].get("visible",True):
            continue
        if a.meta.get("labels") or b.meta.get("labels"):
            moving = True
        if bool(a.batches)!=bool(b.batches):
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
    if moving:
        labels = _label_area(owner, previous)
        if labels is None:
            return None
        damage |= labels
    return damage


class Overlay(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._axes = None

    def axes(self, q, metrics):
        """数据帧可共用刻度，视图、主题、标定或排版环境改变时再次计算。"""
        owner = self.parentWidget()
        key = (owner._grid, owner.camera.revision, q.plot, owner.size(),
               self.devicePixelRatioF(), owner.navigator.geometry(), owner.navigator.isHidden(),
               self.logicalDpiX(), self.logicalDpiY(), metrics.height(), metrics.averageCharWidth(),
               owner._selected is not None, bool(owner._option.get("title")))
        if self._axes is None or key != self._axes[0]:
            self._axes = key, axis_layout(owner,q,metrics)
        return self._axes[1]

    def invalidate_axes(self):
        self._axes = None

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            owner = self.parentWidget()
            annotations(painter, owner, self)
            if owner.tooltip.active:
                painter.setRenderHint(QPainter.Antialiasing)
                owner.tooltip._paint_panel(painter)
        finally:
            painter.end()
