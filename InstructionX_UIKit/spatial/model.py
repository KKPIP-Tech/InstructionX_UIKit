# -*- coding: utf-8 -*-
"""本地原点点块与不可变场景。大数组在宿主构建快照时冻结一次。"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from numbers import Integral
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .gaussian import GaussianBlock
import numpy as np

from .._instruments.model import FrameMeta, freeze
from .camera import Vec3, _vector
from .transform import TransformSample, TransformTree
from .twin import Entity, MeshAsset, ordered


def _integer(value, key="revision"):
    if not isinstance(value, Integral) or isinstance(value, bool) or value < 0:
        raise ValueError(key)
    return int(value)


def _key(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("id")
    return value


def _array(value, columns=None, *, count=None, integral=False, finite=True):
    a = np.asarray(value)
    if (a.ndim != (1 if columns is None else 2) or
            columns is not None and a.shape[1] != columns or
            count is not None and len(a) != count or
            a.dtype.kind not in ("iu" if integral else "fiu") or
            finite and not np.isfinite(a).all()):
        raise ValueError("shape/dtype/finite")
    return a


def _points(values):
    return freeze(_array(values, 3).astype(np.float64, copy=False))


@dataclass(frozen=True, slots=True, eq=False)
class CloudBlock:
    """xyz 是相对 origin 的局部米制坐标，from_xyz 默认处理世界坐标和坏点。"""

    block_id: str
    xyz: np.ndarray
    frame_id: str = "map"
    revision: int = 0
    origin: Vec3 = (0., 0., 0.)
    source_ids: np.ndarray | None = None
    source_offset: int = 0
    intensity: np.ndarray | None = None
    rgb: np.ndarray | None = None
    ring: np.ndarray | None = None
    label: np.ndarray | None = None
    time_offset_ns: np.ndarray | None = None
    invalid_count: int = 0
    deskewed: bool = True
    layer: str = "cloud"
    bounds: tuple[Vec3, Vec3] | None = field(init=False)

    def __post_init__(self):
        for k in (self.block_id, self.frame_id, self.layer):
            _key(k)
        for n in (self.revision, self.source_offset, self.invalid_count):
            _integer(n)
        origin = _vector(self.origin)
        a = _array(self.xyz, 3).astype(np.float32, copy=False)
        if not np.isfinite(a).all():
            raise ValueError("xyz")
        object.__setattr__(self, "origin", origin)
        object.__setattr__(self, "xyz", freeze(a))
        for name in ("source_ids", "intensity", "rgb", "ring", "label", "time_offset_ns"):
            data = getattr(self, name)
            if data is None:
                continue
            arr = _array(data, 3 if name == "rgb" else None, count=len(a),
                         integral=name not in {"intensity", "rgb"})
            if name == "rgb":
                if arr.dtype.kind in "iu":
                    if np.any((arr < 0) | (arr > 255)):
                        raise ValueError("rgb")
                    arr = arr.astype(np.float32)/255.
                if np.any((arr < 0) | (arr > 1)):
                    raise ValueError("rgb")
            if name == "source_ids" and (arr < 0).any():
                raise ValueError("source_ids")
            object.__setattr__(self, name, freeze(arr))
        bounds = None if not len(a) else (
            _vector(a.min(axis=0) + np.asarray(origin)),
            _vector(a.max(axis=0) + np.asarray(origin)))
        object.__setattr__(self, "bounds", bounds)

    @classmethod
    def from_xyz(cls, block_id, xyz, *, origin=None, **options):
        """输入为所属坐标系的绝对值。坏点同步过滤全部属性并保留源行号。"""
        a = _array(xyz, 3, finite=False)
        valid = np.isfinite(a).all(axis=1)
        for name in ("source_ids", "intensity", "rgb", "ring", "label", "time_offset_ns"):
            if options.get(name) is None:
                continue
            col = _array(options[name], 3 if name == "rgb" else None, count=len(a), finite=False)
            valid &= np.isfinite(col).all(axis=1) if col.ndim == 2 else np.isfinite(col)
            options[name] = col
        if not valid.all():
            if options.get("source_ids") is None:
                options["source_ids"] = np.arange(len(a), dtype=np.int64) + options.get("source_offset", 0)
            for name, col in options.items():
                if isinstance(col, np.ndarray) and name in (
                        "source_ids", "intensity", "rgb", "ring", "label", "time_offset_ns"):
                    options[name] = col[valid]
            options["invalid_count"] = int((~valid).sum())
            a = a[valid]
        if origin is None:
            origin = a[0] if len(a) else (0., 0., 0.)
        origin = _vector(origin)
        return cls(block_id, (a - np.asarray(origin)).astype(np.float32), origin=origin, **options)

    def source_id(self, row: int) -> int:
        if not 0 <= row < len(self.xyz):
            raise IndexError(row)
        return int(self.source_ids[row]) if self.source_ids is not None else int(self.source_offset + row)

    @property
    def nbytes(self):
        return sum(a.nbytes for a in (self.xyz, self.source_ids, self.intensity, self.rgb, self.ring,
                                      self.label, self.time_offset_ns) if a is not None)

    def world_xyz(self):
        return self.xyz + np.asarray(self.origin, dtype=np.float64)


def _unique(items, cls, key):
    result = tuple(items)
    if not all(isinstance(item, cls) for item in result):
        raise TypeError(key)
    if len({getattr(item, key) for item in result}) != len(result):
        raise ValueError(key)
    return result


@dataclass(frozen=True, slots=True)
class SpatialScene:
    """整体替换的地图。会话由 meta.source、meta.session、epoch 和 clock_id 限定。"""

    meta: FrameMeta = FrameMeta()
    stamp_ns: int = 0
    revision: int = 0
    clouds: tuple[CloudBlock, ...] = ()
    fixed_frame: str = "map"
    clock_id: str = "monotonic"
    epoch: int = 0
    transforms: tuple[TransformSample, ...] = ()
    meshes: tuple[MeshAsset, ...] = ()
    entities: tuple[Entity, ...] = ()
    gaussians: tuple[GaussianBlock, ...] = ()

    def __post_init__(self):
        if not isinstance(self.meta, FrameMeta):
            raise TypeError("meta")
        for v in (self.stamp_ns, self.revision, self.epoch):
            _integer(v)
        _key(self.fixed_frame)
        object.__setattr__(self, "transforms", tuple(self.transforms))
        TransformTree(self.transforms, root=self.fixed_frame)
        object.__setattr__(self, "meshes", _unique(self.meshes, MeshAsset, "mesh_id"))
        object.__setattr__(self, "entities", ordered(self.entities))
        from .gaussian import GaussianBlock
        object.__setattr__(self, "gaussians", _unique(self.gaussians, GaussianBlock, "block_id"))
        if any(g.frame_id != self.fixed_frame for g in self.gaussians):
            raise ValueError("gaussian_frame")
        _key(self.clock_id)
        object.__setattr__(self, "clouds", _unique(self.clouds, CloudBlock, "block_id"))

    @property
    def scope(self):
        return self.meta.source, self.meta.session, self.epoch, self.clock_id


@dataclass(frozen=True, slots=True)
class SceneDelta:
    """一次地图修订。任何一个块发生冲突时，整个更新失败。"""

    base_revision: int
    revision: int
    stamp_ns: int
    meta: FrameMeta = FrameMeta()
    epoch: int = 0
    clock_id: str = "monotonic"
    clouds: tuple[CloudBlock, ...] = ()
    remove: tuple[str, ...] = ()
    loop_closure: bool = False
    transforms: tuple[TransformSample, ...] | None = None
    entities: tuple[Entity, ...] | None = None
    meshes: tuple[MeshAsset, ...] | None = None
    gaussians: tuple[GaussianBlock, ...] | None = None

    def __post_init__(self):
        if not isinstance(self.meta, FrameMeta):
            raise TypeError("meta")
        for v in (self.stamp_ns, self.base_revision, self.revision, self.epoch):
            _integer(v)
        _key(self.clock_id)
        object.__setattr__(self, "clouds", _unique(self.clouds, CloudBlock, "block_id"))
        if self.gaussians is not None:
            from .gaussian import GaussianBlock
            object.__setattr__(self, "gaussians", _unique(self.gaussians, GaussianBlock, "block_id"))
        if self.entities is not None:
            object.__setattr__(self, "entities", ordered(self.entities))
        if self.meshes is not None:
            object.__setattr__(self, "meshes", _unique(self.meshes, MeshAsset, "mesh_id"))
        if self.transforms is not None:
            object.__setattr__(self, "transforms", tuple(self.transforms))
        removed = tuple(_key(k) for k in self.remove)
        if len(set(removed)) != len(removed) or set(removed).intersection(b.block_id for b in self.clouds):
            raise ValueError("remove")
        object.__setattr__(self, "remove", removed)

    @property
    def scope(self):
        return self.meta.source, self.meta.session, self.epoch, self.clock_id

    def apply(self, scene: SpatialScene) -> SpatialScene:
        if (self.scope != scene.scope or self.base_revision != scene.revision
                or self.revision <= self.base_revision or self.stamp_ns < scene.stamp_ns):
            raise ValueError("base_revision")
        blocks = {block.block_id: block for block in scene.clouds}
        for key in self.remove:
            if blocks.pop(key, None) is None:
                raise ValueError("unknown_block")
        for block in self.clouds:
            old = blocks.get(block.block_id)
            if old is not None and block.revision <= old.revision:
                raise ValueError("block_revision")
            blocks[block.block_id] = block
        return replace(scene, revision=self.revision, stamp_ns=self.stamp_ns, meta=self.meta,
                       transforms=scene.transforms if self.transforms is None else self.transforms,
                       entities=scene.entities if self.entities is None else self.entities,
                       meshes=scene.meshes if self.meshes is None else self.meshes,
                       gaussians=scene.gaussians if self.gaussians is None else self.gaussians,
                       clouds=tuple(blocks.values()))
