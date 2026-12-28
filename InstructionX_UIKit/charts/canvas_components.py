# -*- coding: utf-8 -*-
"""Chart tooltip 与坐标指示器的 Canvas 原生场景。"""

from PySide6.QtCanvasPainter import QCanvasPainter, QCanvasPath
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPainterPathStroker

from .._shadow import shadow_key
from ..theme import T, ThemeManager
from .axes import CalendarCoord, GridCoord, PolarCoord, SingleAxisCoord
from .canvas_paths import path_from_qpainter
from .canvas_static import CanvasStaticScene, _box_shadow, _line, _text

__all__ = ["CanvasTooltipScene", "build_tooltip_scene"]


class CanvasTooltipScene(CanvasStaticScene):
    def __init__(self, commands, key, box):
        super().__init__(commands, key)
        self.box = QRectF(box)

    def draw(self, painter):
        painter.resetClipping()
        super().draw(painter)


def _dashed(commands, start, end, color):
    source = QPainterPath(start)
    source.lineTo(end)
    stroker = QPainterPathStroker()
    stroker.setWidth(1.0)
    stroker.setCapStyle(Qt.SquareCap)
    stroker.setDashPattern(Qt.DashLine)
    commands.append(("fill", path_from_qpainter(stroker.createStroke(source)), QColor(color)))


def _marker(commands, coord, pos):
    color = QColor(T("color.border.strong"))
    if isinstance(coord, GridCoord):
        x = min(max(pos.x(), coord.plot.left()), coord.plot.right())
        y = min(max(pos.y(), coord.plot.top()), coord.plot.bottom())
        _dashed(commands, QPointF(x, coord.plot.top()), QPointF(x, coord.plot.bottom()), color)
        _dashed(commands, QPointF(coord.plot.left(), y), QPointF(coord.plot.right(), y), color)
    elif isinstance(coord, PolarCoord):
        _line(commands, coord.center, pos, color)
        radius = ((pos.x() - coord.center.x()) ** 2 + (pos.y() - coord.center.y()) ** 2) ** 0.5
        if radius > 1:
            path = QCanvasPath(2)
            path.ellipse(QRectF(coord.center.x() - radius, coord.center.y() - radius,
                                radius * 2, radius * 2))
            commands.append(("stroke", path, color, 1.0))
    elif isinstance(coord, SingleAxisCoord):
        x = min(max(pos.x(), coord.plot.left()), coord.plot.right())
        _dashed(commands, QPointF(x, coord.rect.top() + 8),
                QPointF(x, coord.rect.bottom() - 8), color)
    elif isinstance(coord, CalendarCoord):
        day = coord.date_at(pos)
        if day is not None:
            rect = coord.cell_rect(day).adjusted(0.5, 0.5, -0.5, -0.5)
            path = QCanvasPath(4)
            path.rect(rect)
            commands.append(("stroke", path, QColor(T("color.primary")), 1.4))
    else:
        raise NotImplementedError(f"Canvas tooltip 坐标指示器未实现: {type(coord).__name__}")


def build_tooltip_scene(chart):
    tooltip = chart.tooltip
    commands = []
    linked_keys = []
    for linked in chart._links.markers(chart):
        _dashed(commands, *linked)
        a, b, color = linked
        linked_keys.append((a.x(), a.y(), b.y(), color.getRgb()))
    if getattr(chart, "_keyboard", None) and (mark := chart._keyboard.ring()):
        point, color, radius = mark
        path = QCanvasPath(2)
        path.ellipse(QRectF(point.x()-radius, point.y()-radius, radius*2, radius*2))
        commands.append(("stroke",path,color,2.))
        linked_keys.append((point.x(),point.y(),radius,color.getRgb()))
    linked_key = tuple(linked_keys) or None
    if not tooltip.shown or not tooltip.active:
        return CanvasTooltipScene(commands, linked_key, QRectF()) if commands else None
    pos = tooltip._pos
    marker = tooltip._marker_pos if tooltip._marker_pos is not None else pos
    shadow = shadow_key("sm")
    key = (
        chart.width(), chart.height(), ThemeManager.instance().effective_mode, shadow,
        chart._label_revision, linked_key, tooltip._outline,
        pos.x(), pos.y(), marker.x(), marker.y(), tooltip._active_row, tooltip._crosshair,
        tuple((color.getRgb() if color is not None else None, name, str(value))
              for color, name, value in tooltip._lines),
    )
    coord = chart._coord_at(marker)
    if tooltip._crosshair and coord is not None:
        _marker(commands, coord, marker)
    if tooltip._outline is not None:
        from .hover_scale import outlines
        for path, color, width in outlines(tooltip):
            commands.append(("stroke",path_from_qpainter(path),color,width))
    if (focus := tooltip.focus_dot()) is not None:
        pt, color = focus
        for r, ink in ((5., QColor(T("color.bg.elevated"))), (3.5, color)):
            commands.append(("fill_circle", QRectF(pt.x()-r,pt.y()-r,2*r,2*r), QColor(ink)))
    box, radius, font, lines = tooltip._layout()
    _box_shadow(commands, box, radius, shadow)
    commands.append(("round_rect_border", box, radius, QColor(T("color.bg.elevated")),
                     QColor(T("color.border")), 1.0))
    for color, dot, label, bounds in lines:
        if dot is not None:
            commands.append(("fill_circle", dot, QColor(color)))
        _text(commands, label, bounds, font, QColor(T("color.text.primary")),
              QCanvasPainter.TextAlign.Left, QCanvasPainter.TextBaseline.Middle)
    return CanvasTooltipScene(commands, key, box)
