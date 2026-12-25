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


def _patch_indices(
    visible: np.ndarray, buckets: int, start: int,
    previous: LineGeometry, changed: tuple[int, int],
) -> np.ndarray:
    """仅重新选择与修改区间相交的像素桶，沿用未改动部分的原始下标。"""
    n = len(visible)
    if n <= buckets:
        return previous.indices
    first = (changed[0] - start) * buckets // n
    end = (changed[1] - 1 - start) * buckets // n + 1
    if end - first > 64:
        # 大批量变化交给向量化采样，避免在 Python 中逐桶遍历。
        return sample_indices(visible, buckets) + start
    left = (first * n + buckets - 1) // buckets
    right = (end * n + buckets - 1) // buckets
    before, after = previous.indices.searchsorted([start + left, start + right])
    middle = [start] if left == 0 else []
    lo = left
    for bucket in range(first, end):
        hi = ((bucket + 1) * n + buckets - 1) // buckets
        values = visible[lo:hi]
        a, b = int(values.argmin()), int(values.argmax())
        for i in sorted((a, b)):
            idx = start + lo + i
            if not middle or middle[-1] != idx:
                middle.append(idx)
        lo = hi
    if right == n and middle[-1] != start + n - 1:
        middle.append(start + n - 1)
    return np.concatenate((previous.indices[:before], np.asarray(middle, dtype=np.int64),
                           previous.indices[after:]))


def line_geometry(
    values: np.ndarray, width: int, height: int, stroke: float,
    start: int = 0, stop: int | None = None,
    *, previous: LineGeometry | None = None, changed: tuple[int, int] | None = None,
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
    if previous is not None and changed is not None:
        if not start <= changed[0] < changed[1] <= stop:
            raise ValueError("折线局部更新必须位于当前可见区间")
        indices = _patch_indices(visible, buckets, start, previous, changed)
        local = indices - start
    else:
        local = sample_indices(visible, buckets)
        indices = local + start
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
    indices.flags.writeable = points.flags.writeable = False
    return LineGeometry(indices, points, radius)


def changed_segments(
    geometry: LineGeometry, previous: LineGeometry | None,
) -> list[tuple[int, int]]:
    """按顶点槽比较线段端点，返回需要重写的半开线段区间，最多 32 批。"""
    points = geometry.points
    if not len(points):
        return []
    if previous is None or previous.radius != geometry.radius or not len(previous.points):
        return [(0, max(1, len(points) - 1))]
    if min(len(points), len(previous.points)) == 1:
        return [] if np.array_equal(points, previous.points) else [(0, max(1, len(points) - 1))]
    shared = min(len(points), len(previous.points))
    dirty = np.ones(len(points), dtype=bool)
    dirty[:shared] = (points[:shared] != previous.points[:shared]).any(axis=1)
    segments = dirty[:-1] | dirty[1:]
    boundaries = np.flatnonzero(np.diff(segments, prepend=False, append=False))
    if len(boundaries) > 64:
        return [(int(boundaries[0]), int(boundaries[-1]))]
    return [(int(first), int(stop)) for first, stop in boundaries.reshape(-1, 2)]


def line_vertices(
    geometry: LineGeometry, first: int = 0, stop: int | None = None,
) -> np.ndarray:
    """每段生成两个三角形，片元阶段按局部距离计算圆角和抗锯齿覆盖率。

    顶点顺序为设备位置 xy、沿线与法线距离、段长、半径。相邻线段和
    零长度单点都使用同一绘制批次，显存上限由可见像素列数决定。
    """
    points = geometry.points[first:None if stop is None else stop + 1]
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
