# -*- coding: utf-8 -*-
"""独立实验折线图元。只绘制等间距有限数值序列，默认图表后端不受影响。"""

from __future__ import annotations

import math
import os
import operator

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..i18n import default_text, resolve
from ..theme import T, ThemeManager
from ._line_geometry import line_geometry, line_values
from .viewport import _SOFTWARE_PLATFORMS

__all__ = ["LinePrimitiveView"]


class LinePrimitiveView(QWidget):
    """可选 QRhi 折线原型，按设备像素采样。调用方持有数据源和更新调度。"""

    frame_submitted = Signal()
    backend_changed = Signal(str)

    def __init__(self, parent=None, *, stroke_width: float = 2.0, software: bool = False):
        super().__init__(parent)
        self._stroke = float(stroke_width)
        if not math.isfinite(self._stroke) or not 0 < self._stroke <= 128:
            raise ValueError("折线宽度应在 0 到 128 之间且大于 0")
        self._values = line_values([])
        self._range = (0, 0)
        self._cached = self._key = None
        self._changed = None
        self._generation = 0
        self._surface = None
        self._reason = ""
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        ThemeManager.instance().theme_changed.connect(self._request_frame)
        if (software or QGuiApplication.platformName() in _SOFTWARE_PLATFORMS
                or os.getenv("UIKIT_CHART_BACKEND", "").lower() == "raster"):
            self._reason = default_text("chart.software")
            return
        try:
            from ._line_rhi import LineRhiSurface
            self._surface = LineRhiSurface(self)
            self._surface.setGeometry(self.rect())
            self._surface.failed.connect(self._fallback, Qt.QueuedConnection)
            self._surface.frameSubmitted.connect(self.frame_submitted)
        except (ImportError, RuntimeError, AttributeError) as exc:
            self._fallback(str(exc))

    def _fallback(self, reason):
        self._reason = reason
        if self._surface is not None:
            surface, self._surface = self._surface, None
            surface.hide()
            surface.deleteLater()
        self.update()
        self.backend_changed.emit("raster")

    def set_data(self, values) -> None:
        """用调用方的一维序列替换当前数据并复位可见区间。"""
        self._values = line_values(values)
        self.set_visible_range(0, len(self._values))

    def update_data(self, start: int, values) -> None:
        """从原始下标 start 起等长替换一段数值，保持可见区间和其余数据不变。"""
        start = operator.index(start)
        patch = line_values(values)
        stop = start + len(patch)
        if not 0 <= start <= stop <= len(self._values):
            raise ValueError("折线局部更新超出数据范围")
        if not len(patch) or np.array_equal(self._values[start:stop], patch):
            return
        # 只改动组件独占的副本。几何缓存拥有独立的只读坐标和下标。
        self._values.flags.writeable = True
        try:
            self._values[start:stop] = patch
        finally:
            self._values.flags.writeable = False
        left, right = max(start, self._range[0]), min(stop, self._range[1])
        if left >= right:
            return
        if self._changed is not None:
            left = min(left, self._changed[0])
            right = max(right, self._changed[1])
        self._changed = (left, right)
        self._request_frame()

    def set_visible_range(self, start: int, stop: int) -> None:
        """设置按原始下标截取的半开区间，区间外数据不参与纵向映射。"""
        start, stop = operator.index(start), operator.index(stop)
        if not 0 <= start <= stop <= len(self._values):
            raise ValueError("折线可见区间超出数据范围")
        self._range = (start, stop)
        self._generation += 1
        self._cached = self._key = None
        self._changed = None
        self._request_frame()

    def _request_frame(self, *_args):
        (self._surface if self._surface is not None else self).update()

    def _geometry(self, width, height):
        key = (width, height, self.devicePixelRatioF())
        if key != self._key or self._changed is not None:
            self._cached = line_geometry(
                self._values, width, height, self._stroke * key[2], *self._range,
                previous=self._cached if key == self._key else None,
                changed=self._changed,
            )
            self._key = key
            self._changed = None
        return self._cached

    def render_stats(self) -> dict:
        """返回设备、最近几何和实际命令计数。软件绘制时不计 GPU 上传或绘制。"""
        result = dict(backend="raster", buffer_id=0, buffer_bytes=0, vertices=0,
                      uploads=0, upload_bytes=0, draws=0, last_upload_offset=0,
                      last_upload_bytes=0, last_upload_regions=0)
        if self._surface is not None:
            result.update(self._surface.stats)
            result["backend"] = result["backend"] or "pending"
        result.update(source_count=len(self._values), visible_range=self._range,
                      sampled_count=0 if self._cached is None else len(self._cached.indices),
                      fallback_reason=resolve(self, self._reason))
        return result

    def _stroke_color(self):
        return QColor(T("color.primary"))

    def _background_color(self):
        return QColor(T("color.bg.base"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._surface is not None:
            self._surface.setGeometry(self.rect())

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), self._background_color())
            if self._surface is not None:
                return
            dpr = self.devicePixelRatioF()
            size = self.size() * dpr
            geometry = self._geometry(max(1, size.width()), max(1, size.height()))
            points = geometry.points
            if not len(points):
                return
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(1 / dpr, 1 / dpr)
            painter.setPen(QPen(self._stroke_color(), geometry.radius * 2,
                                Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            first = QPointF(*points[0])
            if len(points) == 1:
                painter.drawPoint(first)
                return
            path = QPainterPath(first)
            for point in points[1:]:
                path.lineTo(QPointF(*point))
            painter.drawPath(path)
