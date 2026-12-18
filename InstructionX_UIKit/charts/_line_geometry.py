# -*- coding: utf-8 -*-
"""折线图元原型共用几何。像素列采样保留原始下标，软件和 QRhi 使用同一坐标。"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from .data import NumericBuffer
from .sampling import sample_indices


@dataclass(frozen=True, slots=True)
class LineGeometry:
    """设备像素坐标和原始数据下标，不引用调用方可变数组。"""

    indices: np.ndarray
    points: np.ndarray
    radius: float


def line_values(values) -> np.ndarray:
    """只接受一维有限数值。拒绝无效点，避免跨越缺失数据连线。"""
    source = values.raw if isinstance(values, NumericBuffer) else values
    if np.iscomplexobj(source):
        raise ValueError("折线数据必须是实数")
    result = np.array(source, dtype=np.float64, order="C", copy=True)
    if result.ndim != 1 or not np.isfinite(result).all():
        raise ValueError("折线数据必须是一维有限数值序列")
    result.flags.writeable = False
    return result


def line_geometry(
    values: np.ndarray, width: int, height: int, stroke: float,
    start: int = 0, stop: int | None = None,
) -> LineGeometry:
    """将半开可见区间映射到物理视口，保留首尾并为圆形端帽留边。"""
    if width < 1 or height < 1 or not math.isfinite(stroke) or stroke <= 0:
        raise ValueError("折线视口尺寸和线宽必须为正数")
    stop = len(values) if stop is None else stop
    if not 0 <= start <= stop <= len(values):
        raise ValueError("折线可见区间超出数据范围")
    visible = values[start:stop]
    radius = stroke * 0.5
    inset = min(radius + 1, width * 0.5, height * 0.5)
    span = width - 2 * inset
    buckets = max(2, math.floor(span))
    local = sample_indices(visible, buckets)
    points = np.empty((len(local), 2), dtype=np.float32)
    if len(local):
        # 在归一化前缩放，异号且接近浮点上限的值也不会溢出。
        sampled = visible[local]
        minimum, maximum = float(sampled.min()), float(sampled.max())
        if minimum == maximum:
            points[:, 1] = height * 0.5
        else:
            scale = max(abs(minimum), abs(maximum))
            fraction = ((maximum / scale - sampled / scale)
                        / (maximum / scale - minimum / scale))
            points[:, 1] = inset + fraction * (height - 2 * inset)
        points[:, 0] = (inset + local * (span / (len(visible) - 1))
                        if len(visible) > 1 else width * 0.5)
    indices = local + start
    indices.flags.writeable = points.flags.writeable = False
    return LineGeometry(indices, points, radius)


def line_vertices(geometry: LineGeometry) -> np.ndarray:
    """每段生成两个三角形，片元阶段按局部距离计算圆角和抗锯齿覆盖率。

    顶点顺序为设备位置 xy、沿线与法线距离、段长、半径。相邻线段和
    零长度单点都使用同一绘制批次，显存上限由可见像素列数决定。
    """
    points = geometry.points
    if not len(points):
        return np.empty((0, 6), dtype=np.float32)
    origins = points[:-1] if len(points) > 1 else points
    delta = points[1:] - origins if len(points) > 1 else np.zeros_like(points)
    lengths = np.hypot(delta[:, 0], delta[:, 1])
    tangent = delta / np.where(lengths > 0, lengths, 1)[:, None]
    tangent[lengths == 0] = (1, 0)
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    margin = geometry.radius + 1
    vertices = np.empty((len(origins), 6, 6), dtype=np.float32)
    for i, (end, side) in enumerate((
        (False, -1), (True, -1), (True, 1), (False, -1), (True, 1), (False, 1),
    )):
        along = lengths + margin if end else np.full_like(lengths, -margin)
        across = side * margin
        vertices[:, i, :2] = origins + tangent * along[:, None] + normal * across
        vertices[:, i, 2] = along
        vertices[:, i, 3] = across
        vertices[:, i, 4] = lengths
        vertices[:, i, 5] = geometry.radius
    return vertices.reshape(-1, 6)
