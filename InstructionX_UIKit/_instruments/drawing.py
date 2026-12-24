# -*- coding: utf-8 -*-
"""北向为零、顺时针为正的逻辑像素绘图原语。"""

from __future__ import annotations

from contextlib import contextmanager
from math import atan2, ceil, cos, degrees, hypot, radians, sin

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from .._draw import annular_sector, draw_arc
from ..theme import T
from ..tokens import TokenState


def delta(target: float, origin: float) -> float:
    """最短有向角，范围为 [−180, 180)。"""
    return (target - origin + 180) % 360 - 180


def polar(center: QPointF, radius: float, bearing: float) -> QPointF:
    a = radians(bearing)
    return QPointF(center.x() + radius * sin(a), center.y() - radius * cos(a))


def bearing_distance(center: QPointF, point: QPointF) -> tuple[float, float]:
    offset = point - center
    return degrees(atan2(offset.x(), -offset.y())) % 360, hypot(offset.x(), offset.y())


def segment_distance(pos, start, end):
    """到有限线段的最短拾取距离，允许退化为单点。"""
    ab = end-start
    t = QPointF.dotProduct(pos-start, ab)/max(1.e-9, QPointF.dotProduct(ab, ab))
    offset = pos-start-ab*max(0, min(t, 1))
    return hypot(offset.x(), offset.y())


def disc(center: QPointF, radius: float) -> QRectF:
    return QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)


def sector(center: QPointF, inner: float, outer: float, start: float, span: float) -> QPainterPath:
    return annular_sector(disc(center, outer), disc(center, inner) if inner else None, 90 - start, -span)


def ink(role: str, opacity: float = 1.0) -> QColor:
    c = QColor(T("color." + role))
    c.setAlphaF(opacity)
    return c


def pen(role: str, width: float = 1, dashed: bool = False, opacity: float = 1.0) -> QPen:
    return QPen(ink(role, opacity), width, Qt.DashLine if dashed else Qt.SolidLine,
                Qt.RoundCap, Qt.RoundJoin)


def arc(p, center, radius, start, span, role="instrument.grid", width=1):
    draw_arc(p, disc(center, radius), 90 - start, -span, pen(role, width))


def ticks(p, center, radius, start, span, count, major=5, role="text.secondary",
          length=8, *, minor=True):
    """均匀径向分度。整圆的首尾只绘制一次，窄表可隐藏次刻度。"""
    if not 0 < count <= 1440 or major < 1:
        raise ValueError("分度数超出绘制范围")
    for i in range(count + int(abs(span) < 360)):
        big = i % major == 0
        if not big and not minor:
            continue
        a = start + i * span / count
        p.setPen(pen(role, 1.6 if big else 1, opacity=1 if big else .64))
        p.drawLine(polar(center, radius, a), polar(center, radius - length * (1 if big else .55), a))


def marker(p, center, angle, radius, size=6, *, hollow=False, role=None):
    """实测用实心三角，选定用空心菱形，在灰度下仍可区分。"""
    role = role or ("instrument.selected" if hollow else "instrument.actual")
    tip = polar(center, radius, angle)
    mid = polar(tip, size, angle)
    points = [tip, polar(mid, size, angle - 90)]
    if hollow:
        points.append(polar(mid, size, angle))
    points.append(polar(mid, size, angle + 90))
    p.setPen(pen(role, 2))
    p.setBrush(Qt.NoBrush if hollow else ink(role))
    p.drawPolygon(QPolygonF(points))


def label(p, box: QRectF, value, role="text.primary", scale="md", *,
          align=Qt.AlignCenter, weight="regular", elide=True):
    """按实际字体测量，避免绘制越过相邻列。返回未经省略的文字宽度。"""
    text = str(value)
    font = TokenState.instance().font(scale, weight)
    metrics = QFontMetricsF(font)
    width = metrics.horizontalAdvance(text)
    if box.width() > 0 and box.height() > 0:
        p.setFont(font)
        p.setPen(ink(role))
        if elide and width > box.width():
            text = metrics.elidedText(text, Qt.ElideRight, box.width())
        p.drawText(box, align | Qt.AlignVCenter | Qt.TextSingleLine, text)
    return width


@contextmanager
def clipped(p: QPainter, region):
    p.save()
    try:
        if isinstance(region, QPainterPath):
            p.setClipPath(region, Qt.IntersectClip)
        else:
            p.setClipRect(region, Qt.IntersectClip)
        yield
    finally:
        p.restore()


class StaticLayer:
    """每个表位仅保留一个图层。外部在令牌、字体或语言变化时主动清空。"""

    def __init__(self):
        self.clear()

    def clear(self):
        self._key = self._pixmap = None

    def draw(self, p, widget, geometry_key, render):
        dpr = widget.devicePixelRatioF()
        w, h = widget.width(), widget.height()
        key = (geometry_key, w, h, dpr, T("color.bg.base"), widget.font().key(),
               widget.property("density"), widget.layoutDirection(), widget.isEnabled())
        if w <= 0 or h <= 0:
            return
        if key != self._key:
            pixmap = QPixmap(ceil(w * dpr), ceil(h * dpr))
            if pixmap.isNull():
                self.clear()
                render(p)
                return
            pixmap.setDevicePixelRatio(dpr)
            pixmap.fill(Qt.transparent)
            with QPainter(pixmap) as painter:
                painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
                render(painter)
            self._key, self._pixmap = key, pixmap
        p.drawPixmap(0, 0, self._pixmap)
