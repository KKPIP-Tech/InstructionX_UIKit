# -*- coding: utf-8 -*-
"""Chart 静态轴、标题与图例的 Canvas 原生绘制命令。"""

import math

from PySide6.QtCanvasPainter import QCanvasBoxShadow, QCanvasPainter, QCanvasPath
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QFontMetricsF, QTransform

from ..theme import T
from .axes import (
    CalendarCoord,
    GridCoord,
    PolarCoord,
    SingleAxisCoord,
    chart_font,
    format_value,
)
from .canvas_labels import paint_label
from .canvas_paths import path_from_qpainter

__all__ = ["CanvasStaticScene", "build_static_scene", "static_scene_key"]


class CanvasStaticScene:
    def __init__(self, commands, key):
        self.commands = tuple(commands)
        self.key = key
        self.stroke_groups = None

    def draw(self, painter):
        painter.resetClipping()
        painter.save()
        try:
            painter.setTransform(QTransform())
            painter.setAntialias(1.0)
            for command in self.commands:
                kind = command[0]
                if kind == "clip_rect":
                    painter.setClipRect(command[1])
                elif kind == "fill_rect":
                    _kind, rect, color = command
                    painter.setFillStyle(color)
                    painter.fillRect(rect)
                elif kind == "stroke":
                    _kind, path, color, width = command
                    painter.setStrokeStyle(color)
                    painter.setLineWidth(width)
                    painter.stroke(path)
                elif kind == "fill":
                    _kind, path, color = command
                    painter.setFillStyle(color)
                    painter.fill(path)
                elif kind == "gradient_fill":
                    _kind, path, gradient = command
                    painter.setFillStyle(gradient.build())
                    painter.fill(path)
                elif kind == "fill_run":
                    _kind, paths, color = command
                    painter.setFillStyle(color)
                    for path in paths:
                        painter.fill(path)
                elif kind == "stroke_pen":
                    _kind, path, color, width, cap, join = command
                    painter.setStrokeStyle(color)
                    painter.setLineWidth(width)
                    painter.setLineCap(cap)
                    painter.setLineJoin(join)
                    group = self.stroke_groups.get(id(path)) if self.stroke_groups else None
                    if group is None:
                        painter.stroke(path)
                    else:
                        group.draw(painter, width)
                elif kind == "fill_circle":
                    _kind, rect, color = command
                    painter.setFillStyle(color)
                    painter.beginPath()
                    painter.ellipse(rect)
                    painter.fill()
                elif kind == "round_rect_border":
                    _kind, rect, radius, fill_color, border_color, width = command
                    painter.setFillStyle(fill_color)
                    painter.setStrokeStyle(border_color)
                    painter.setLineWidth(width)
                    painter.beginPath()
                    painter.roundRect(rect, radius)
                    painter.fill()
                    painter.stroke()
                elif kind == "round_rect":
                    _kind, rect, radius, color = command
                    painter.setFillStyle(color)
                    painter.beginPath()
                    painter.roundRect(rect, radius)
                    painter.fill()
                elif kind == "box_shadow":
                    painter.drawBoxShadow(command[1])
                elif kind == "gradient_path":
                    _kind, rect, path, gradient, border_color, width = command
                    painter.setFillStyle(gradient.build())
                    painter.setStrokeStyle(border_color)
                    painter.setLineWidth(width)
                    painter.fill(path)
                    painter.stroke(path)
                elif kind == "save":
                    painter.save()
                elif kind == "restore":
                    painter.restore()
                elif kind == "translate":
                    _kind, point = command
                    painter.translate(point.x(), point.y())
                elif kind == "rotate":
                    _kind, degrees = command
                    painter.rotate(math.radians(degrees))
                elif kind == "scale":
                    _kind, sx, sy = command
                    painter.scale(sx, sy)
                elif kind == "text":
                    _kind, text, rect, font, color, align, baseline = command
                    paint_label(painter, text, rect, font, color, align, baseline)
                elif kind == "text_run":
                    _kind, labels, font, color, align, baseline = command
                    painter.setFont(font)
                    painter.setFillStyle(color)
                    painter.setTextAlign(align)
                    painter.setTextBaseline(baseline)
                    for label, bounds in labels:
                        painter.fillText(label, bounds)
                elif kind == "field_plane":
                    painter._chart_fields.draw(painter,command[1])
                elif kind == "field_texture":
                    painter._chart_images.draw(painter, command[1])
                elif kind == "grid_pattern":
                    _kind, rect, path, ox, oy, step, color = command
                    renderer = getattr(self, "grid_renderer", None)
                    if renderer is None:
                        raise RuntimeError("网格路径缺少 Canvas 渲染宿主")
                    renderer.grid_pattern(rect, path, ox, oy, step, color, painter)
                else:
                    raise ValueError(f"未知 Canvas 静态命令: {kind!r}")
        finally:
            painter.restore()


def static_scene_key(chart):
    return (
        chart._static_layer_key(),
        repr(chart.title.opt), repr(chart.legend.opt),
        tuple((renderer.name, renderer.visible, renderer.color().getRgb())
              for renderer in chart.series_renderers),
    )


def _box_shadow(commands, rect, radius, spec):
    """一次原生绘制完成整块柔影，避免相邻描边的暗纹和空隙。"""
    blur, offset, color = spec
    if not color[3]:
        return
    # Qt 6.11 和 6.12 都支持从矩形构造，再分别设置阴影属性。
    shadow = QCanvasBoxShadow(rect.translated(*offset))
    shadow.setRadius(radius)
    # Canvas 的 blur 表示滤波宽度，软件路径使用卷积支撑半径。
    # 对齐两者直边从峰值到透明的衰减范围。
    shadow.setBlur(blur * 0.75)
    shadow.setColor(QColor(*color))
    commands.append(("box_shadow", shadow))


def _line(commands, start, end, color, width=1.0):
    path = QCanvasPath(2)
    path.moveTo(start)
    path.lineTo(end)
    commands.append(("stroke", path, QColor(color), float(width)))


def _text(commands, text, rect, font, color, align, baseline):
    commands.append(("text", str(text), QRectF(rect), font, QColor(color), align, baseline))


def _grid(commands, coord):
    from .scales import label, tick_layout
    from .styles import grid_color as resolve_grid
    font = coord.x_axis.label_font()
    fm = QFontMetricsF(font)
    grid_color = resolve_grid(coord.option)
    axis_color = QColor(T("color.border.strong"))
    text_color = QColor(T("color.text.secondary"))
    name_color = QColor(T("color.text.tertiary"))
    plot, rect = coord.plot, coord.rect
    if getattr(coord, "_right_axis", False):
        from .panels import right_labels
        _line(commands, plot.bottomRight(), plot.topRight(), axis_color)
        for text, box, y in right_labels(coord, fm):
            if y is not None:
                _line(commands, QPointF(plot.right(),y), QPointF(plot.right()+4,y), axis_color)
            _text(commands, text, box, font, name_color if y is None else text_color,
                  QCanvasPainter.TextAlign.Right if y is None else QCanvasPainter.TextAlign.Left,
                  QCanvasPainter.TextBaseline.Middle)
        return
    for tick, py in coord._y_ticks(fm):
        _line(commands, QPointF(plot.left(), py), QPointF(plot.right(), py), grid_color)
        _text(commands, label(coord.y_axis, tick),
              QRectF(rect.left(), py - fm.height() / 2,
                     max(8.0, plot.left() - rect.left() - 6), fm.height()),
              font, text_color, QCanvasPainter.TextAlign.Right,
              QCanvasPainter.TextBaseline.Middle)
    if coord.x_axis.type == "category":
        from .styles import preset
        # 稠密类目已按实际字宽排布，平行线彼此不相交，标签也位于绘图区之外。
        # 仅合并显式预设的同色竖线，旧配置仍保留原始的命令次序。
        path = None
        if preset(coord.option) and len(coord.x_axis.categories) > max(1., plot.width()):
            path = QCanvasPath()
            commands.append(("stroke", path, grid_color, 1.))
        for px, category in coord._category_ticks(fm, font):
            if path is None:
                _line(commands, QPointF(px, plot.top()), QPointF(px, plot.bottom()), grid_color)
            else:
                path.moveTo(px, plot.top())
                path.lineTo(px, plot.bottom())
            if category is not None:
                _text(commands, category, QRectF(px - 40, plot.bottom() + 4, 80, fm.height()),
                      font, text_color, QCanvasPainter.TextAlign.Center,
                      QCanvasPainter.TextBaseline.Top)
    else:
        for px, box, text in tick_layout(coord, fm):
            _line(commands, QPointF(px, plot.top()), QPointF(px, plot.bottom()), grid_color)
            if text is not None:
                _text(commands, text, box, font, text_color, QCanvasPainter.TextAlign.Center,
                      QCanvasPainter.TextBaseline.Top)
    _line(commands, plot.bottomLeft(), plot.bottomRight(), axis_color)
    _line(commands, plot.bottomLeft(), plot.topLeft(), axis_color)
    if coord.x_axis.name:
        _text(commands, coord.x_axis.name,
              QRectF(plot.right() - 80, plot.bottom() + 4 + fm.height(), 80, fm.height()),
              font, name_color, QCanvasPainter.TextAlign.Right,
              QCanvasPainter.TextBaseline.Top)
    if coord.y_axis.name:
        _text(commands, coord.y_axis.name,
              QRectF(rect.left(), plot.top() - fm.height() - 4, 120, fm.height()),
              font, name_color, QCanvasPainter.TextAlign.Left,
              QCanvasPainter.TextBaseline.Bottom)


def _polar(commands, coord):
    grid_color = QColor(T("color.border"))
    text_color = QColor(T("color.text.secondary"))
    font = coord.radius_axis.label_font()
    fm = QFontMetricsF(font)
    ticks = coord.radius_axis.ticks()
    span = coord.radius_axis.vmax - coord.radius_axis.vmin
    for tick in ticks[1:]:
        fraction = 1.0 if span == 0 else (tick - coord.radius_axis.vmin) / span
        commands.append(("stroke", path_from_qpainter(coord._ring_path(fraction)),
                         QColor(grid_color), 1.0))
    if coord.angle_axis.type == "category" and coord.angle_axis.categories:
        import math
        count = len(coord.angle_axis.categories)
        for index, category in enumerate(coord.angle_axis.categories):
            theta = -math.pi / 2 + index / count * 2 * math.pi
            outer = QPointF(coord.center.x() + coord.radius * math.cos(theta),
                            coord.center.y() + coord.radius * math.sin(theta))
            _line(commands, coord.center, outer, grid_color)
            lx = coord.center.x() + (coord.radius + 14) * math.cos(theta)
            ly = coord.center.y() + (coord.radius + 14) * math.sin(theta)
            _text(commands, category, QRectF(lx - 40, ly - fm.height() / 2, 80, fm.height()),
                  font, text_color, QCanvasPainter.TextAlign.Center,
                  QCanvasPainter.TextBaseline.Middle)
    for tick in ticks[1:]:
        fraction = 1.0 if span == 0 else (tick - coord.radius_axis.vmin) / span
        _text(commands, format_value(tick),
              QRectF(coord.center.x() + 2,
                     coord.center.y() - coord.radius * fraction - fm.height() / 2,
                     48, fm.height()),
              font, text_color, QCanvasPainter.TextAlign.Left,
              QCanvasPainter.TextBaseline.Middle)


def _single_axis(commands, coord):
    axis_color = QColor(T("color.border.strong"))
    grid_color = QColor(T("color.border"))
    text_color = QColor(T("color.text.secondary"))
    font = coord.axis.label_font()
    fm = QFontMetricsF(font)
    _line(commands, QPointF(coord.plot.left(), coord.line_y),
          QPointF(coord.plot.right(), coord.line_y), axis_color)
    for tick in coord.axis.ticks():
        px = coord.axis.map(tick, coord.plot.left(), coord.plot.right())
        _line(commands, QPointF(px, coord.line_y - 4), QPointF(px, coord.line_y + 4),
              grid_color)
        _text(commands, format_value(tick), QRectF(px - 40, coord.label_y, 80, fm.height()),
              font, text_color, QCanvasPainter.TextAlign.Center,
              QCanvasPainter.TextBaseline.Top)
    if coord.axis.name:
        _text(commands, coord.axis.name,
              QRectF(coord.plot.right() + 6, coord.line_y - fm.height() / 2, 80, fm.height()),
              font, QColor(T("color.text.tertiary")), QCanvasPainter.TextAlign.Left,
              QCanvasPainter.TextBaseline.Middle)


def _legend(commands, chart):
    legend = chart.legend
    if not legend.shown or not legend._item_rects:
        return
    font = chart_font(T("font.xs"))
    fm = QFontMetricsF(font)
    for (name, fallback), rect in zip(legend._items, legend._item_rects):
        enabled = chart.is_series_visible(name)
        live = legend._item_color(name) if enabled else None
        swatch = QColor(live) if live is not None else QColor(fallback)
        if not enabled:
            swatch = QColor(T("color.text.disabled"))
        text_color = QColor(T("color.text.primary")) if enabled \
            else QColor(T("color.text.disabled"))
        box = QRectF(rect.left(), rect.center().y() - 4.5, 9, 9)
        commands.append(("round_rect", box, 2.0, swatch))
        _text(commands, legend.label(name, rect, fm), QRectF(box.right() + 5, rect.top(),
                                     rect.width() - 14, rect.height()),
              font, text_color, QCanvasPainter.TextAlign.Left,
              QCanvasPainter.TextBaseline.Middle)


def _title(commands, chart):
    title = chart.title
    rect = QRectF(0, 0, chart.width(), title.height())
    if not title.text or rect.height() <= 0:
        return
    align = str(title.opt.get("left") or "left")
    title_font = chart_font(T("font.title.md"), T("font.weight.semibold"))
    sub_font = chart_font(T("font.sm"))
    fm_title, fm_sub = QFontMetricsF(title_font), QFontMetricsF(sub_font)
    text_width = fm_title.horizontalAdvance(title.text)
    sub_width = fm_sub.horizontalAdvance(title.subtext) if title.subtext else 0.0
    width = max(text_width, sub_width)
    if align == "center":
        x = rect.center().x() - width / 2
    elif align == "right":
        x = rect.right() - width - 8
    else:
        try:
            x = rect.left() + float(align)
        except (TypeError, ValueError):
            x = rect.left() + 8
    y = rect.top() + 2
    _text(commands, title.text, QRectF(x, y, text_width + 4, fm_title.height()),
          title_font, QColor(T("color.text.primary")), QCanvasPainter.TextAlign.Left,
          QCanvasPainter.TextBaseline.Middle)
    if title.subtext:
        y += fm_title.height() + 2
        _text(commands, title.subtext, QRectF(x, y, sub_width + 4, fm_sub.height()),
              sub_font, QColor(T("color.text.secondary")), QCanvasPainter.TextAlign.Left,
              QCanvasPainter.TextBaseline.Middle)


def _calendar(commands, coord):
    color = QColor(T("color.text.tertiary"))
    font = chart_font(T("font.xs"))
    fm = QFontMetricsF(font)
    for label, box, right in coord._axis_labels(fm):
        align = QCanvasPainter.TextAlign.Right if right else QCanvasPainter.TextAlign.Left
        _text(commands, label, box, font, color, align, QCanvasPainter.TextBaseline.Middle)


def build_static_scene(chart):
    chart._layout_all()
    commands = [("fill_rect", QRectF(chart.rect()).adjusted(-1, -1, 1, 1),
                 QColor(T("color.bg.base")))]
    for coord in chart.coords:
        if isinstance(coord, GridCoord):
            from .styles import preset
            if not preset(coord.option) or (coord.option.get("grid") or {}).get("show", True):
                _grid(commands, coord)
        elif isinstance(coord, PolarCoord):
            _polar(commands, coord)
        elif isinstance(coord, SingleAxisCoord):
            _single_axis(commands, coord)
        elif isinstance(coord, CalendarCoord):
            _calendar(commands, coord)
        else:
            raise NotImplementedError(f"Canvas 静态轴未实现: {type(coord).__name__}")
    _legend(commands, chart)
    _title(commands, chart)
    return CanvasStaticScene(commands, static_scene_key(chart))
