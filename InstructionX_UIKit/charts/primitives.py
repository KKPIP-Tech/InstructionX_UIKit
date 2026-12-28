# -*- coding: utf-8 -*-
"""图表扩展的共享几何。布局和命中在界面线程完成，绘制快照只持有值。"""

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF

from ..theme import T
from .axes import chart_font


def ink(value, default=None, opacity=1.0):
    """保留调用方指定的透明度；无效颜色按当前主题回退。"""
    color = QColor(value) if value is not None else QColor()
    if not color.isValid():
        color = QColor(default if default is not None else T("color.text.primary"))
    color.setAlphaF(color.alphaF() * min(1., max(0., float(opacity))))
    return color


def path_of(points, closed=False):
    path = QPainterPath()
    if len(points):
        path.addPolygon(QPolygonF(points))
        if closed:
            path.closeSubpath()
    return path


def rectangle(rect, radius=0):
    path = QPainterPath()
    if radius:
        path.addRoundedRect(rect.normalized(), radius, radius)
    else:
        path.addRect(rect.normalized())
    return path


def ellipse(center, rx, ry=None):
    path = QPainterPath()
    path.addEllipse(center, rx, rx if ry is None else ry)
    return path


@dataclass(frozen=True, slots=True)
class Ramp:
    stops: tuple

    def brush(self, path, canvas):
        if canvas:
            from PySide6.QtCanvasPainter import QCanvasLinearGradient as Gradient
        else:
            from PySide6.QtGui import QLinearGradient as Gradient
        rect = path.boundingRect()
        gradient = Gradient(rect.topLeft(), rect.bottomLeft())
        for offset, color in self.stops:
            gradient.setColorAt(offset, color)
        return gradient


def paint_fill(style, base, alpha=1.):
    opacity = style.get("opacity", alpha)
    if "gradient" in style:
        return Ramp(tuple((offset, ink(color, base, opacity)) for offset, color in style["gradient"]))
    return ink(style.get("color"), base, opacity)


@dataclass(frozen=True, slots=True)
class Shape:
    path: QPainterPath
    fill: QColor | Ramp | None
    stroke: QColor | None
    width: float
    cap: str
    join: str


@dataclass(frozen=True, slots=True)
class Texture:
    rect: QRectF
    image: QImage
    smooth: bool


@dataclass(frozen=True, slots=True)
class Label:
    text: str
    rect: QRectF
    color: QColor
    size: float


class Geometry:
    """按调用顺序记录几何和文字。Canvas 与软件参考使用相同裁剪和形状。"""

    def __init__(self, plot):
        self.plot = QRectF(plot)
        self.items = []
        self.margin = None

    def shape(self, path, fill=None, stroke=None, width=1.0, cap="round", join="round"):
        if path.isEmpty() or not self.plot.intersects(path.boundingRect().adjusted(-1, -1, 1, 1)):
            return
        self.items.append(Shape(path, fill, stroke, float(width), cap, join))

    def line(self, points, color, width=1.0):
        if len(points) > 1 and width > 0:
            self.shape(path_of(points), stroke=color, width=width)

    def polyline(self, points, style, base):
        color = ink(style.get("color"), base, style.get("opacity", 1.0))
        width = float(style.get("width", 1.5))
        kind = style.get("type", "solid")
        cap = style.get("cap", "round")
        join = style.get("join", "round")
        if len(points) < 2 or width <= 0:
            return
        if kind not in ("dashed", "dotted"):
            self.shape(path_of(points), stroke=color, width=width, cap=cap, join=join)
            return
        # 以累计弧长划分，跨越折点时不复位相位，两条绘制路径完全一致。
        import math
        dash, gap = (width * 4, width * 3) if kind == "dashed" else (.1, width * 2.5)
        path = QPainterPath(points[0])
        drawing, remaining = True, dash
        for a, b in zip(points, points[1:]):
            size = math.hypot(b.x() - a.x(), b.y() - a.y())
            if not size:
                continue
            cursor = 0
            while cursor < size:
                step = min(size - cursor, remaining)
                cursor += step
                target = a + (b - a) * (cursor / size)
                if drawing:
                    path.lineTo(target)
                else:
                    path.moveTo(target)
                remaining -= step
                if remaining < 1e-6:
                    drawing = not drawing
                    remaining = dash if drawing else gap
        self.shape(path, stroke=color, width=width, cap=cap, join=join)

    def box(self, rect, fill, stroke=None, width=1.0, radius=0):
        self.shape(rectangle(rect, radius), fill, stroke, width)

    def dot(self, center, radius, color, stroke=None, width=1.0):
        if radius > 0:
            self.shape(ellipse(center, radius), color, stroke, width)

    def texture(self, rect, image, *, smooth=False):
        if not image.isNull() and self.plot.intersects(rect):
            self.items.append(Texture(QRectF(rect), QImage(image), smooth))

    def label(self, rect, text, color=None, size=None):
        if text is not None and str(text) and self.plot.intersects(rect):
            self.items.append(Label(str(text), QRectF(rect), ink(color), size or T("font.xs")))

    def reference(self, painter):
        painter.save()
        try:
            painter.setClipRect(self.plot, Qt.IntersectClip)
            for item in self.items:
                if isinstance(item, Texture):
                    painter.setRenderHint(QPainter.SmoothPixmapTransform, item.smooth)
                    painter.drawImage(item.rect, item.image)
                    continue
                if isinstance(item, Label):
                    painter.setPen(item.color)
                    painter.setFont(chart_font(item.size))
                    painter.drawText(item.rect, Qt.AlignCenter, item.text)
                    continue
                if item.fill is not None:
                    fill = item.fill
                    painter.fillPath(item.path, fill.brush(item.path, False)
                                     if isinstance(fill, Ramp) else fill)
                if item.stroke is not None and item.width > 0:
                    cap = {"butt": Qt.FlatCap, "square": Qt.SquareCap}.get(item.cap, Qt.RoundCap)
                    join = {"bevel": Qt.BevelJoin, "miter": Qt.MiterJoin}.get(item.join, Qt.RoundJoin)
                    pen = QPen(item.stroke, item.width, Qt.SolidLine, cap, join)
                    painter.strokePath(item.path, pen)
        finally:
            painter.restore()
        if self.margin is not None:
            self.margin.reference(painter)

    def canvas(self):
        from PySide6.QtCanvasPainter import QCanvasPainter
        from .canvas_paths import path_from_qpainter
        from .canvas_static import CanvasStaticScene, _text

        commands = [("clip_rect", QRectF(self.plot))]
        for item in self.items:
            if isinstance(item, Texture):
                commands.append(("field_texture", item))
                continue
            if isinstance(item, Label):
                _text(commands, item.text, item.rect, chart_font(item.size), item.color,
                      QCanvasPainter.TextAlign.Center, QCanvasPainter.TextBaseline.Middle)
                continue
            path = path_from_qpainter(item.path)
            if item.fill is not None:
                fill = item.fill
                commands.append(("fill", path, fill.brush(item.path, True)
                                 if isinstance(fill, Ramp) else QColor(fill)))
            if item.stroke is not None and item.width > 0:
                commands.append(("stroke_pen", path, QColor(item.stroke), item.width,
                                 QCanvasPainter.LineCap[item.cap.title()],
                                 QCanvasPainter.LineJoin[item.join.title()]))
        if self.margin is not None:
            # 两个独立裁剪域。恢复图层裁剪后再画色标，避免把数据带到轴外。
            commands = [("save",), *commands, ("restore",), *self.margin.canvas().commands]
        return CanvasStaticScene(commands, None)
