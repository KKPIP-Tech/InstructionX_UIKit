# -*- coding: utf-8 -*-
"""visualMap 等 Chart 组件的 Canvas 原生绘制场景。"""

from PySide6.QtCanvasPainter import QCanvasPainter, QCanvasPath
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor

from ..theme import T, ThemeManager
from .axes import chart_font
from .canvas_brush import LinearGradient
from .canvas_marks import append_native_components, is_native_component, native_component_key
from .canvas_static import CanvasStaticScene, _text
from .interact import VisualMapComponent

__all__ = ["build_component_scene", "component_scene_key"]


def _visual_map(commands, component):
    bar = QRectF(component._bar)
    if bar.isNull():
        return
    colors = tuple(QColor(color) for color in component.colors())
    if component.orient == "vertical":
        gradient = LinearGradient(bar.topLeft(), bar.bottomLeft(), colors[::-1])
    else:
        gradient = LinearGradient(bar.topLeft(), bar.topRight(), colors)
    path = QCanvasPath(4)
    path.roundRect(bar, 3.0)
    commands.append(("gradient_path", bar, path, gradient,
                     QColor(T("color.border")), 1.0))
    font = chart_font(T("font.xs"))
    color = QColor(T("color.text.secondary"))
    for text, rect, align in component._labels():
        direction = (QCanvasPainter.TextAlign.Right if align == Qt.AlignRight
                     else QCanvasPainter.TextAlign.Left)
        _text(commands, text, rect, font, color, direction, QCanvasPainter.TextBaseline.Middle)


def _check_components(chart):
    for component in chart.components:
        if isinstance(component, VisualMapComponent) or is_native_component(component):
            continue
        if callable(getattr(component, "paint", None)):
            raise NotImplementedError(
                f"Canvas 组件未实现: {type(component).__name__}")


def component_scene_key(chart):
    _check_components(chart)
    result = []
    for component in chart.components:
        if isinstance(component, VisualMapComponent):
            rect = component._bar
            result.append((id(component), component.min, component.max, component.orient,
                           tuple(component.colors()),
                           (rect.left(), rect.top(), rect.width(), rect.height())))
    return ThemeManager.instance().mode, tuple(result), native_component_key(chart)


def build_component_scene(chart):
    key = component_scene_key(chart)
    if not key[1] and not key[2]:
        return None
    commands = []
    for component in chart.components:
        if isinstance(component, VisualMapComponent):
            _visual_map(commands, component)
    append_native_components(commands, chart)
    return CanvasStaticScene(commands, key)
