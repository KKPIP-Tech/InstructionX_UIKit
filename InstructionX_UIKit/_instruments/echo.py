# -*- coding: utf-8 -*-
"""回波门与屏幕像素的同一坐标定义。无覆盖和遮蔽使用不同方向的纹理。"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage

from .drawing import bearing_distance, delta, ink, polar
from .model import _FrozenSequence


@dataclass(frozen=True)
class PolarView:
    """局部方位为零的方向在屏幕上的顺时针角。圆周扫描从首束中心起算。"""

    center: QPointF
    radius: float
    extent: float
    angle: float = 0
    full: bool = True
    start: float = 0
    stop: float = 360
    vertical: bool = False

    def project(self, angle, distance):
        screen_angle = self.angle + (-angle if self.vertical else angle)
        return polar(self.center, self.radius * (distance / self.extent), screen_angle)

    def inverse(self, point):
        screen_angle, distance = bearing_distance(self.center, point)
        offset = screen_angle - self.angle
        if self.vertical:
            offset = -offset
        mid = (self.start + self.stop) / 2
        azimuth = offset % 360 if self.full else mid + delta(offset, mid)
        return azimuth, distance / self.radius * self.extent


class EchoGrid:
    """单次扫描。负值只在内部表示缺测和遮蔽，源强度不得为负。"""

    def __init__(self, intensity, valid, reason=None, *, previous=None):
        import numpy as np
        levels = np.asarray(intensity)
        mask = np.asarray(valid)
        if (levels.ndim != 2 or levels.size == 0 or levels.dtype.kind not in "iu"
                or levels.shape != mask.shape or mask.dtype.kind != "b"
                or np.any(levels < 0)):
            raise ValueError("回波和有效掩码必须是同形的非空二维整数与布尔矩阵")
        self.rows, self.cols = levels.shape
        self.cells = np.minimum(levels, 4).astype(np.int8)
        self.cells[~mask] = -1
        self._reasons = self._blocked = None
        if reason is not None:
            # 只借用前一帧相同只读原因的判定结果。有效掩码随扫描变化，必须重新组合。
            if previous is not None and previous._reasons is reason:
                blocked = previous._blocked
                if blocked.shape != mask.shape:
                    raise ValueError("回波缺测原因尺寸与本次扫描不同")
            else:
                causes = np.asarray(reason)
                if causes.shape != mask.shape or causes.dtype.kind != "U":
                    raise ValueError("回波缺测原因应为同形文字矩阵")
                blocked = causes == "blocked"
                blocked.setflags(write=False)
            if type(reason) is _FrozenSequence:
                self._reasons, self._blocked = reason, blocked
            self.cells[(~mask) & blocked] = -2
        self.has_echo = bool(np.any(self.cells > 0))
        self.has_blocked = bool(np.any(self.cells == -2))
        self.has_missing = bool(np.any(self.cells == -1))
        self.cells.setflags(write=False)

    def at(self, view: PolarView, angle, distance):
        """与绘制一致的最近方位束及左闭右开距离门，最远边界并入末门。"""
        if not 0 <= distance <= view.extent:
            return None
        if view.full:
            row = floor((angle % 360) * self.rows / 360 + .5) % self.rows
        elif view.start <= angle <= view.stop:
            row = floor((angle - view.start) / (view.stop - view.start) * (self.rows - 1) + .5)
        else:
            return None
        col = min(self.cols - 1, floor(distance / view.extent * self.cols))
        return int(self.cells[row, col])

    def image(self, view: PolarView, rect: QRectF, dpr: float, *, transparent_zero=False):
        """以目标设备像素中心反投影，分条处理。独立 QImage 不引用临时数组。"""
        import numpy as np
        width, height = ceil(rect.width() * dpr), ceil(rect.height() * dpr)
        img = QImage(width, height, QImage.Format_ARGB32)
        if img.isNull():
            return img
        img.setDevicePixelRatio(dpr)
        raster = np.frombuffer(img.bits(), dtype=np.uint32).reshape(height, width)
        palette = np.asarray([ink("instrument.scope").rgba()] + [
            ink(f"instrument.echo.{j}").rgba() for j in range(1, 5)
        ], dtype=np.uint32)
        if transparent_zero:
            palette[0] = 0
        missing, blocked = ink("instrument.uncovered").rgba(), ink("instrument.draft").rgba()
        x = np.arange(width)[None, :]
        dx = (x + .5) / dpr + rect.left() - view.center.x()
        for top in range(0, height, 128):
            y = np.arange(top, min(top + 128, height))[:, None]
            dy = (y + .5) / dpr + rect.top() - view.center.y()
            radius = np.hypot(dx, dy) / view.radius
            angle = np.degrees(np.arctan2(dx, -dy)) - view.angle
            if view.vertical:
                angle = -angle
            inside = radius <= 1
            if view.full:
                row = np.floor((angle % 360) * self.rows / 360 + .5).astype(int) % self.rows
            else:
                middle = (view.start + view.stop) * .5
                angle = middle + (angle - middle + 180) % 360 - 180
                inside &= (angle >= view.start) & (angle <= view.stop)
                t = (angle - view.start) / (view.stop - view.start)
                row = np.floor(t.clip(0, 1) * (self.rows - 1) + .5).astype(int)
            col = np.minimum(self.cols - 1, np.floor(radius * self.cols).astype(int))
            levels = self.cells[row, col]
            strip = palette[levels.clip(min=0)]
            if self.has_missing:
                strip[(levels == -1) & ((x + y) % round(7*dpr) < 2*dpr)] = missing
            if self.has_blocked:
                strip[(levels == -2) & ((x - y) % round(7*dpr) < 2*dpr)] = blocked
            strip[~inside] = 0
            raster[top:top + len(y)] = strip
        return img
