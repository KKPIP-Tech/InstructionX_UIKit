# -*- coding: utf-8 -*-
"""北向为零、顺时针为正的逻辑像素绘图原语。"""

from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from math import atan2, ceil, cos, degrees, hypot, radians, sin

from PySide6.QtCore import QObject, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
)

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


def _make_pen(color, width, dashed, opacity):
    c = QColor(color)
    c.setAlphaF(opacity)
    return QPen(c, width, Qt.DashLine if dashed else Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


_stroke = lru_cache(maxsize=192)(_make_pen)


def pen(role: str, width: float = 1, dashed: bool = False, opacity: float = 1.0) -> QPen:
    # 直接以解析后的颜色为键。按值返回，调用处变更画笔不会影响后续读数。
    color = T("color." + role)
    if isinstance(color, str):
        return QPen(_stroke(color, width, dashed, opacity))
    return _make_pen(color, width, dashed, opacity)


def arc(p, center, radius, start, span, role="instrument.grid", width=1):
    draw_arc(p, disc(center, radius), 90 - start, -span, pen(role, width))


def ticks(p, center, radius, start, span, count, major=5, role="text.secondary",
          length=8, *, minor=True):
    """均匀径向分度。整圆的首尾只绘制一次，窄表可隐藏次刻度。"""
    if not 0 < count <= 1440 or major < 1:
        raise ValueError("分度数超出绘制范围")
    primary, secondary = pen(role, 1.6), pen(role, 1, opacity=.64)
    for i in range(count + int(abs(span) < 360)):
        big = i % major == 0
        if not big and not minor:
            continue
        a = start + i * span / count
        p.setPen(primary if big else secondary)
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


class _LabelStyles(QObject):
    """应用级有限样式。只保留字体和度量对象，读数、地名和业务文案不存入缓存。"""

    def __init__(self, app):
        super().__init__(app)
        self.entries = {}
        app.fontChanged.connect(self.clear)
        app.fontDatabaseChanged.connect(self.clear)
        app.primaryScreenChanged.connect(self.clear)
        TokenState.instance().token_changed.connect(self.clear)
        TokenState.instance().mode_changed.connect(self.clear)

    def clear(self, *_):
        self.entries.clear()

    def style(self, scale, weight, device, static):
        key = scale, weight, device.logicalDpiY(), device.devicePixelRatioF(), static
        if key not in self.entries:
            if len(self.entries) >= 64:
                self.entries.clear()
            font = TokenState.instance().font(scale, weight)
            if static:
                # 静态标注可能绘制到控件或缓存位图。两种目标都使用灰度抗锯齿，
                # 避免将设备特有的 RGB 子像素顺序烘入可复用的图层。
                font.setStyleStrategy(font.styleStrategy() | QFont.NoSubpixelAntialias)
            self.entries[key] = font, QFontMetricsF(font)
        return self.entries[key]


def _label_style(scale, weight, device, static):
    app = QGuiApplication.instance()
    if (styles := getattr(app, "_uikit_instrument_labels", None)) is None:
        styles = app._uikit_instrument_labels = _LabelStyles(app)
    return styles.style(scale, weight, device, static)


_TEXT_FLAGS = Qt.AlignVCenter.value | Qt.TextSingleLine.value


def label(p, box: QRectF, value, role="text.primary", scale="md", *,
          align=Qt.AlignCenter, weight="regular", elide=True, static=False):
    """按实际字体测量，返回未经省略的文字宽度。静态层及其直绘路径均传入 static=True。"""
    text = str(value)
    font, metrics = _label_style(scale, weight, p.device(), static)
    width = metrics.horizontalAdvance(text)
    if box.width() > 0 and box.height() > 0:
        p.setFont(font)
        p.setPen(ink(role))
        if elide and width > box.width():
            text = metrics.elidedText(text, Qt.ElideRight, box.width())
        p.drawText(box, int(align) | _TEXT_FLAGS, text)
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

    def base(self, p, widget, geometry_key, render):
        """缓存从不透明底色开始绘制的表盘。保留子控件在设备像素内的小数偏移。"""
        if getattr(p, "_instrument_canvas", False):
            render(p)
            return
        t = p.deviceTransform()
        dpr = widget.devicePixelRatioF()
        if (not widget.isEnabled() or p.opacity() != 1 or t.m11() != dpr or t.m22() != dpr
                or t.m12() or t.m21() or not t.isAffine() or not widget._running()):
            render(p)
            return
        dx, dy = t.dx() % 1, t.dy() % 1
        key = ("base", geometry_key, widget.size(), dpr, dx, dy, T("color.bg.base"),
               widget.font().key(), widget.property("density"), widget.layoutDirection(), widget.logicalDpiY())
        if self._key != key:
            self.clear()
            width = ceil(widget.width()*dpr+dx)
            height = ceil(widget.height()*dpr+dy)
            if width*height > 4096*2160:
                render(p)
                return
            pixmap = QPixmap(width, height)
            if pixmap.isNull():
                render(p)
                return
            pixmap.setDevicePixelRatio(dpr)
            pixmap.fill(ink("bg.base"))
            with QPainter(pixmap) as painter:
                painter.setRenderHints(p.renderHints())
                painter.translate(dx/dpr, dy/dpr)
                render(painter)
            self._key, self._pixmap = key, pixmap
        p.drawPixmap(QPointF(-dx/dpr, -dy/dpr), self._pixmap)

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
