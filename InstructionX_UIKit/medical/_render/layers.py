# -*- coding: utf-8 -*-
"""单色切面、采样和模型矩阵。软件参照与设备提交共用同一份源索引。"""

from dataclasses import dataclass
from math import isfinite

import numpy as np

from ..documents import FrameRef, Mesh, Volume


def normalized16(pixels):
    """有符号时用偏置保留全部 65536 个码值，避免负值重解释。"""
    if pixels.dtype.kind not in "iu" or pixels.dtype.itemsize > 2:
        raise ValueError("plane.precision")
    if pixels.dtype.kind == "i":
        return np.bitwise_xor(pixels.astype(np.int16, copy=False).view(np.uint16), np.uint16(32768))
    return pixels.astype(np.uint16, copy=False)


def bricks(depth, maximum, overlap=1):
    """返回每个核心层区间及含插值边的读取区间。"""
    if overlap < 0 or maximum <= 2 * overlap or depth < 1:
        raise ValueError("volume.brick")
    step = maximum - 2 * overlap
    for start in range(0, depth, step):
        end = min(start + step, depth)
        yield start, end, max(0, start - overlap), min(depth, end + overlap)


@dataclass(frozen=True, slots=True)
class Plane:
    """体与图像坐标从外边缘 [0,1] 归一化，像素中心为 (i+0.5)/n。"""

    source: FrameRef | Volume
    center: float
    width: float
    invert: bool = False
    linear: bool = False
    origin: tuple = (0., 0., .5)
    dx: tuple = (1., 0., 0.)
    dy: tuple = (0., 1., 0.)
    background: str = "bg.base"

    def __post_init__(self):
        a = self.samples
        if a.ndim != (2 if isinstance(self.source, FrameRef) else 3) and not self.color:
            raise ValueError("plane.dimensions")
        if not isfinite(self.center) or not isfinite(self.width) or self.width < 0:
            raise ValueError("plane.window")
        for vector in (self.origin, self.dx, self.dy):
            if len(vector) != 3 or not np.isfinite(vector).all():
                raise ValueError("plane.basis")

    @property
    def color(self):
        return isinstance(self.source, FrameRef) and self.source.pixels.ndim == 3

    @property
    def samples(self):
        return self.source.pixels if isinstance(self.source, FrameRef) else self.source.voxels

    def coords(self, u, v):
        return np.asarray(self.origin) + np.asarray(u)[..., None] * self.dx + np.asarray(v)[..., None] * self.dy

    def display(self, u, v):
        """双精度软件参考。超出源、缺失和非有限样本为 NaN。"""
        if self.color:
            raise ValueError("plane.scalar")
        c = self.coords(u, v)
        a = self.samples
        a = a if a.ndim == 3 else a[None, ...]
        size = np.array(a.shape[::-1])
        valid = np.all((c >= 0) & (c <= 1), axis=-1)
        pt = np.clip(c * size - (.5 if self.linear else 0.), 0, size - 1)
        base = np.floor(pt).astype(int)
        total = np.zeros(pt.shape[:-1], float)
        mask = getattr(self.source, "valid", None)
        for k in range(8 if self.linear else 1):
            step = np.array([k & 1, k >> 1 & 1, k >> 2 & 1])
            x, y, z = np.moveaxis(np.minimum(base + step, size - 1), -1, 0)
            weight = np.prod(np.where(step, pt - base, 1. - (pt - base)), axis=-1) if self.linear else 1.
            if mask is not None:
                valid &= mask[y, x] | (weight == 0)
            total += np.where(weight == 0, 0., a[z, y, x] * weight)
        values = total * self.source.slope + self.source.intercept
        grey = (np.clip((values - self.center) / self.width + .5, 0, 1) if self.width else
                (values > self.center).astype(float))
        return np.where(valid & np.isfinite(values), 1. - grey if self.invert else grey, np.nan)


@dataclass(frozen=True, slots=True)
class SurfaceMesh:
    """物体坐标进入标准裁剪空间。后端的纵轴与深度修正由设备层完成。"""

    source: Mesh
    transform: np.ndarray
    tint: str = "text.primary"

    def __post_init__(self):
        if self.transform.shape != (4, 4) or not np.isfinite(self.transform).all():
            raise ValueError("mesh.transform")
        if self.source.faces is None or not self.source.faces.size:
            raise ValueError("mesh.faces")

@dataclass(frozen=True, slots=True)
class PlaneGrid:
    """可见图块按唯一键、归一化边界和本地纹理坐标提交。"""

    parts: tuple
    background: str = "medical.bar"
    multiple_planes = True
