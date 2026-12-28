# -*- coding: utf-8 -*-
"""图表的 RHI 视口与离屏软件验证视口。

真实窗口默认使用 ``QCanvasPainterWidget + QRhi`` 直接绘制，由 Qt 按平台
选择 Direct3D 11、Metal、Vulkan 或 OpenGL，不强制图形 API；能力不足时回退
``QQuickView + Scene Graph`` 完整快照路径。
离屏平台没有可呈现窗口，使用同一绘制体的软件视口验证像素和交互。
"""

import logging
import os
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from ..i18n import tr
from .._viewport_activity import RasterActivityMixin

from ..theme import T

logger = logging.getLogger(__name__)

__all__ = ["create_viewport"]

_SOFTWARE_PLATFORMS = ("offscreen", "minimal", "minimalegl")


class _ViewportMixin:
    """把内部视口的事件交给既有 ChartWidget 处理器。"""

    def _init_viewport(self, chart) -> None:
        self._chart = chart
        self._draw_times = {}
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAutoFillBackground(False)
        self.setMinimumSize(0, 0)

    def _draw_snapshot(self):
        """每个绘制阶段只保留最后一个耗时，旧配置的数据不进入新配置。"""
        current = self._chart._opt_version
        return {stage: ms for stage, (version, ms) in self._draw_times.items()
                if version == current}

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._chart.mousePressEvent(event)
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._chart.mouseMoveEvent(event)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._chart.mouseReleaseEvent(event)
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self._chart.mouseDoubleClickEvent(event)
        event.accept()

    def wheelEvent(self, event) -> None:  # noqa: N802
        # 图表没有缩放或指针在绘图区外时，保留忽略状态供滚动容器使用。
        self._chart.wheelEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._chart.leaveEvent(event)
        event.accept()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._chart.enterEvent(event)
        event.accept()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        self._chart.contextMenuEvent(event)
        event.accept()


class _RasterViewport(RasterActivityMixin, _ViewportMixin, QWidget):
    """离屏、显式软件绘制和图形设备不可用时的 QWidget 视口。"""

    def __init__(self, chart) -> None:
        super().__init__(chart)
        self._init_viewport(chart)
        self._init_activity(chart)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        started = time.perf_counter()
        painter = QPainter(self)
        try:
            chart = self._chart
            version = chart._opt_version
            snapshot = chart._resize_preview.snapshot
            if snapshot is not None:
                painter.setRenderHint(QPainter.SmoothPixmapTransform)
                painter.drawPixmap(self.rect(), snapshot, snapshot.rect())
                return
            if chart.static_layer_valid(painter):
                painter.setRenderHint(QPainter.Antialiasing)
                painter.drawPixmap(0, 0, chart._static_pixmap_cache)
                chart._paint_dynamic(painter)
            else:
                chart._paint_contents(painter)
        finally:
            painter.end()
        self._draw_times["raster"] = (version, (time.perf_counter() - started) * 1000)


def create_viewport(chart) -> QWidget:
    """默认直接 Canvas 绘制；离屏或初始化失败时使用软件绘制。"""
    app = QGuiApplication.instance()
    platform = app.platformName() if app is not None else ""
    requested = os.environ.get("UIKIT_CHART_BACKEND", "canvas").strip().lower()
    if platform in _SOFTWARE_PLATFORMS or requested == "raster" or getattr(chart, "_print_view", False):
        return _RasterViewport(chart)
    if requested == "canvas":
        try:
            from .canvas_factory import create_canvas_viewport
            return create_canvas_viewport(chart)
        except (ImportError, RuntimeError) as exc:
            chart._backend_fallback_reason = str(exc)
            logger.info("Canvas 图表能力不足，使用完整 RHI 视口: %s", exc)
    try:
        from .rhi_viewport import create_rhi_viewport
        return create_rhi_viewport(chart)
    except Exception as exc:
        chart._backend_fallback_reason = tr(chart, "chart.fallback", error=exc)
        logger.warning("RHI 图表视口创建失败，使用软件绘制: %s", exc)
        return _RasterViewport(chart)
