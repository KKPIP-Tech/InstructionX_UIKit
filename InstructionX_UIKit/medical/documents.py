# -*- coding: utf-8 -*-
"""只读图像、体、表面、交换字段及版本化用户标注。"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from math import isfinite
from typing import Mapping

import numpy as np

from .models import DocumentRef, frozen, readonly


def _affine(value):
    if value is None:
        return None
    a = readonly(value, dtype=float)
    if (a.shape != (4, 4) or not np.isfinite(a).all() or not np.allclose(a[3], [0, 0, 0, 1])
            or np.linalg.matrix_rank(a[:3, :3]) != 3):
        raise ValueError("geometry.affine")
    return a


@dataclass(frozen=True, slots=True, eq=False)
class Geometry:
    """零基像素中心。矩阵前三列依次对应列、行、层，缺失时禁止换算物理量。"""

    affine: np.ndarray | None = None
    space: str = ""
    unit: str = ""
    calibration: str = ""

    def __post_init__(self):
        object.__setattr__(self, "affine", _affine(self.affine))

    @property
    def calibrated(self):
        return self.affine is not None and bool(self.unit and self.calibration)

    def to_world(self, xyz):
        return self._map(xyz, False)

    def to_index(self, xyz):
        return self._map(xyz, True)

    def _map(self, xyz, inverse):
        if not self.calibrated:
            raise ValueError("geometry.uncalibrated")
        a = np.linalg.inv(self.affine) if inverse else self.affine
        return np.asarray(xyz, dtype=float) @ a[:3, :3].T + a[:3, 3]


@dataclass(frozen=True, slots=True, eq=False)
class FrameRef:
    """原始图像与逐帧强度、有效区域及几何。像素按行、列排列。"""

    ref: DocumentRef
    pixels: np.ndarray
    geometry: Geometry = field(default_factory=Geometry)
    dimensions: Mapping = field(default_factory=dict)
    bits: int = 0
    photometric: str = ""
    slope: float = 1.0
    intercept: float = 0.0
    unit: str = ""
    timestamp_ns: int | None = None
    valid: np.ndarray | None = None
    window: tuple | None = None

    def __post_init__(self):
        a = readonly(self.pixels)
        bits = self.bits or a.dtype.itemsize * 8
        if (a.ndim not in (2, 3) or a.ndim == 3 and a.shape[-1] not in (3, 4)
                or not a.size or not 0 < bits <= a.dtype.itemsize * 8
                or not isfinite(self.slope) or not self.slope or not isfinite(self.intercept)):
            raise ValueError("image.frame")
        if self.valid is not None:
            mask = readonly(self.valid, dtype=bool)
            if mask.shape != a.shape[:2]:
                raise ValueError("image.mask")
            object.__setattr__(self, "valid", mask)
        if self.window is not None:
            center, width = self.window
            if not isfinite(center) or not isfinite(width) or width <= 0:
                raise ValueError("image.window")
            object.__setattr__(self, "window", (center, width))
        object.__setattr__(self, "bits", bits)
        object.__setattr__(self, "pixels", a)
        object.__setattr__(self, "dimensions", frozen(self.dimensions))

    def measurement_geometry(self, anchors):
        """仅当所有源坐标都在一个明确空间区域中，才应用该区域的毫米标定。"""
        zones = self.dimensions.get("regions")
        if not zones:
            return self.geometry
        pts = np.asarray(anchors, dtype=float)
        if pts.ndim != 2 or not len(pts) or pts.shape[1] != 2 or not np.isfinite(pts).all():
            return Geometry()
        left, top = pts.min(axis=0)
        right, bottom = pts.max(axis=0)
        match = None
        for zone in zones:
            x0, y0, x1, y1 = zone["bounds"]
            if right < x0 or left > x1 or bottom < y0 or top > y1:
                continue
            if (match is not None or not zone["mm"] or left < x0 or top < y0 or
                    right > x1 or bottom > y1):
                return Geometry()
            match = zone
        if match is None:
            return Geometry()
        dx, dy = match["mm"]
        affine = np.diag((dx, dy, 1., 1.))
        affine[:2, 3] = -np.asarray(match["bounds"][:2])*(dx, dy)
        return Geometry(affine, "region", "mm", f'0018,6011/{match["key"]}')

    def allows(self, purpose):
        """有损或未验证的帧默认只展示。宿主可独立放行 probe、geometry 或 statistics。"""
        if purpose not in ("probe", "geometry", "statistics"):
            raise ValueError("image.purpose")
        if self.dimensions.get("lossy") or self.dimensions.get("quantitative") is False:
            uses = self.dimensions.get("verified_uses", ())
            return isinstance(uses, (tuple, frozenset)) and purpose in uses
        return True

    def probe(self, x: int, y: int):
        if not self.allows("probe") or not (0 <= y < self.pixels.shape[0] and 0 <= x < self.pixels.shape[1]):
            return None
        if self.valid is not None and not self.valid[y, x]:
            return None
        v = self.pixels[y, x]
        if not np.all(np.isfinite(v)):
            return None
        if np.ndim(v):
            return tuple(v.tolist())
        return v.item() * self.slope + self.intercept


@dataclass(frozen=True, slots=True, eq=False)
class Volume:
    """体素按层、行、列排列，可保留前导的时间与其他维度。"""

    ref: DocumentRef
    voxels: np.ndarray
    geometry: Geometry = field(default_factory=Geometry)
    unit: str = ""
    dimensions: Mapping = field(default_factory=dict)
    frame_keys: tuple = ()
    slope: float = 1.0
    intercept: float = 0.0

    def __post_init__(self):
        a = readonly(self.voxels)
        if (a.ndim < 3 or not a.size or not isfinite(self.slope) or not self.slope
                or not isfinite(self.intercept)):
            raise ValueError("volume")
        object.__setattr__(self, "voxels", a)
        object.__setattr__(self, "dimensions", frozen(self.dimensions))
        object.__setattr__(self, "frame_keys", tuple(self.frame_keys))


@dataclass(frozen=True, slots=True, eq=False)
class Mesh:
    """三维顶点与可选三角面，未显式给定坐标单位时只用模型单位。"""

    ref: DocumentRef
    vertices: np.ndarray
    faces: np.ndarray | None = None
    partition: str = ""
    space: str = ""
    unit: str = ""
    scale: float = 1.0
    calibration: str = ""
    normals: np.ndarray | None = None
    colors: np.ndarray | None = None
    uv: np.ndarray | None = None
    materials: Mapping = field(default_factory=dict)
    source_vertices: np.ndarray | None = None

    def __post_init__(self):
        v = readonly(self.vertices, dtype=float, ndim=2)
        if (not len(v) or v.shape[1] != 3 or not np.isfinite(v).all()
                or not isfinite(self.scale) or self.scale <= 0):
            raise ValueError("mesh.vertices")
        object.__setattr__(self, "vertices", v)
        if self.faces is not None:
            f = readonly(self.faces, ndim=2)
            if f.shape[1] != 3 or f.dtype.kind not in "iu" or (f.size and (f.min() < 0 or f.max() >= len(v))):
                raise ValueError("mesh.faces")
            object.__setattr__(self, "faces", f)
        for name, sizes in (("normals", (3,)), ("colors", (3, 4)), ("uv", (2,))):
            if (a := getattr(self, name)) is not None:
                a = readonly(a, ndim=2)
                if len(a) != len(v) or a.shape[1] not in sizes or not np.isfinite(a).all():
                    raise ValueError(name)
                object.__setattr__(self, name, a)
        if self.source_vertices is not None:
            src = readonly(self.source_vertices, ndim=1)
            if len(src) != len(v) or src.dtype.kind not in "iu" or src.min() < 0:
                raise ValueError("mesh.source_vertices")
            ids = np.argsort(src, kind="stable")
            same = np.flatnonzero(src[ids[1:]] == src[ids[:-1]])
            if len(same) and not np.array_equal(v[ids[same]], v[ids[same+1]]):
                raise ValueError("mesh.source_vertices")
            object.__setattr__(self, "source_vertices", src)
        object.__setattr__(self, "materials", frozen(self.materials))
        if (appearance := self.materials.get("appearance")) is not None:
            from ._materials import validate
            validate(self, appearance)


@dataclass(frozen=True, slots=True)
class MeshPatch:
    """仅完整地替换一个分区。基准修订不连续时由宿主补充快照。"""

    base: DocumentRef
    mesh: Mesh

    def apply(self, original: Mesh) -> Mesh:
        new = self.mesh
        if (self.base != original.ref or self.base.token != new.ref.token
                or self.base.key != new.ref.key or new.ref.revision != self.base.revision + 1
                or (original.partition, original.space, original.unit, original.scale)
                != (new.partition, new.space, new.unit, new.scale)):
            raise ValueError("mesh.snapshot_required")
        return new


@dataclass(frozen=True, slots=True)
class FieldTree:
    """显示字段与原文位置。只接收宿主允许对外展示的内容。"""

    key: str
    value: str = ""
    children: tuple[FieldTree, ...] = ()
    span: tuple[int, int] | None = None
    encoding: str = ""
    mapped: str = ""
    metadata: Mapping = field(default_factory=dict)

    def __post_init__(self):
        items = tuple(self.children)
        if not self.key or not all(isinstance(c, FieldTree) for c in items):
            raise ValueError("fields")
        if self.span is not None:
            start, end = self.span
            if not 0 <= start <= end:
                raise ValueError("span")
            object.__setattr__(self, "span", (start, end))
        object.__setattr__(self, "metadata", frozen(self.metadata))
        object.__setattr__(self, "children", items)


@dataclass(frozen=True, slots=True)
class DisplayEvent:
    """按稳定键应用完整快照或连续版本的局部更新。"""

    ref: DocumentRef
    values: Mapping
    timestamp_ns: int | None = None
    expires_ns: int | None = None
    quality: str = "valid"
    full: bool = True

    def __post_init__(self):
        object.__setattr__(self, "values", frozen(self.values))

    def merge(self, previous: DisplayEvent | None):
        if previous and (previous.ref.token, previous.ref.key) != (self.ref.token, self.ref.key):
            raise ValueError("event.source")
        if previous and self.ref.revision <= previous.ref.revision:
            raise ValueError("event.stale")
        if self.full:
            return self
        if previous is None or self.ref.revision != previous.ref.revision + 1 or not previous.full:
            raise ValueError("event.snapshot_required")
        return replace(self, full=True, values={**previous.values, **self.values})


@dataclass(frozen=True, slots=True)
class Annotation:
    """标注锚点绑定不可变引用，编辑生成新的修订。"""

    ref: DocumentRef
    key: str
    kind: str
    anchors: tuple
    space: str = ""
    revision: int = 0
    metadata: Mapping = field(default_factory=dict)
    schema: int = 1

    def __post_init__(self):
        if self.schema != 1 or not self.key or not self.kind or self.revision < 0:
            raise ValueError("annotation")
        object.__setattr__(self, "anchors", frozen(tuple(self.anchors)))
        object.__setattr__(self, "metadata", frozen(self.metadata))


@dataclass(frozen=True, slots=True)
class Measurement:
    """有效测量必须带来源、方法和单位。无法测量时保留原因。"""

    ref: DocumentRef
    method: str
    value: float | None
    unit: str
    reason: str = ""
    calibration: str = ""

    def __post_init__(self):
        if self.value is None:
            if not self.reason:
                raise ValueError("measurement.reason")
        elif not isfinite(self.value) or self.reason or not self.unit:
            raise ValueError("measurement")
