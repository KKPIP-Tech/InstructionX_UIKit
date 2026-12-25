# -*- coding: utf-8 -*-
"""Canvas 图表视口的能力检查与生产工厂。"""

from PySide6.QtCore import Qt

from .canvas_map import CanvasComponentsChartViewport
from .canvas_visuals import component_scene_key

__all__ = ["create_canvas_viewport"]


def create_canvas_viewport(chart, parent=None):
    CanvasComponentsChartViewport._line_models(chart.series_renderers)
    component_scene_key(chart)
    viewport = CanvasComponentsChartViewport(chart, parent=chart if parent is None else parent)
    # Qt 可能在绘制栈中多次报告设备不可用，等事件返回后再替换视口。
    viewport.renderFailed.connect(viewport._fallback_to_raster, Qt.QueuedConnection)
    return viewport
