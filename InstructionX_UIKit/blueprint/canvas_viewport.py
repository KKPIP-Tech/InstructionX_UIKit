# -*- coding: utf-8 -*-
"""BlueprintCanvas 的直接 QCanvasPainterWidget RHI 视口。"""

import time

from PySide6.QtCanvasPainter import QCanvasPainterWidget
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from ..charts.canvas_item_viewport import CanvasItemLineChartViewport
from .canvas_scene import (
    blueprint_flow_key,
    blueprint_scene_key,
    build_blueprint_flow,
    build_blueprint_scenes,
)
from .viewport import _ViewportMixin

__all__ = ["CanvasBlueprintViewport"]


class _FlowView:
    def __init__(self, scene):
        self._scene = scene
        self._renderer = None
        self._coord = None
        self._plot = None
        self._points = ()
        self._screen_geometry = None
        self._paths = ()
        self._areas = ()
        self._outlines = ()
        self._ripples = ()
        self._dashes = ()
        self._color = QColor(Qt.transparent)
        self._symbol_fill = QColor(Qt.transparent)
        self._symbol_setting = False
        self._symbol_size = 6.0
        self._line_width = 2.0
        self._anim_t = 1.0
        self._visible = True

    def _draw(self, painter, scale=None):
        if self._visible:
            self._scene.draw(painter)

    def close(self):
        pass

    def deleteLater(self):  # noqa: N802
        pass


class CanvasBlueprintViewport(CanvasItemLineChartViewport):
    supports_node_proxy = True
    # 直接 Canvas 绘制节点框和引脚，嵌入的 QWidget 保留原生合成与输入。
    live_node_children = True

    def __init__(self, canvas, parent=None):
        super().__init__(canvas, parent)
        # 与同窗口图表共享画笔时，切回蓝图会丢失部分中文引脚字形。
        # 每个蓝图保留自己的画笔及网格路径组，QRhi 仍由 Qt 自动选择。
        self.setSharedPainter(False)
        self._scene_key = None
        self._flow_key = None

    def _init_viewport(self, canvas):
        _ViewportMixin._init_viewport(self, canvas)
        self._chart = canvas

    def _on_theme_changed(self, *_args):
        # 相同模式下也允许重新应用令牌，不能复用已清空的旧场景。
        self._scene_key = None
        self._flow_key = None
        super()._on_theme_changed(*_args)

    def update(self, *_args):
        """让连续指针事件合并到已排队的同步，不把计时器反复推迟。"""
        if not self._ready:
            return
        self._sync_dirty = True
        if (self._canvas._ui_active and self.isVisible()
                and not self._waiting_for_frame and not self._sync_timer.isActive()):
            self._sync_timer.start(0)

    def _sync_now(self):
        if not self._canvas._ui_active or not self.isVisible() or self._view is None:
            return
        self._sync_timer.stop()
        self._sync_dirty = False
        self._waiting_for_frame = True
        started = time.perf_counter()
        key = blueprint_scene_key(self._canvas)
        if key != self._scene_key:
            static, component, overlay, key = build_blueprint_scenes(self._canvas, key)
            self._static_scene = static
            self._component_scene = component
            self._overlay_scene = overlay
            self._scene_key = key
        flow_key = blueprint_flow_key(self._canvas)
        if flow_key != self._flow_key:
            for model in self._line_views:
                model.close()
                model.deleteLater()
            scene = build_blueprint_flow(self._canvas, flow_key)
            self._line_views = () if scene is None else (_FlowView(scene),)
            self._flow_key = flow_key
        QCanvasPainterWidget.update(self)
        # 节点均为视口的直接子控件，Qt 在视口上层合成它们。
        # 逐帧重新排列整个子控件树会产生多余的层级和重绘事件。
        self.sync_times.append((time.perf_counter() - started) * 1000)
        del self.sync_times[:-120]
