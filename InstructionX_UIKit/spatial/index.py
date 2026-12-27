# -*- coding: utf-8 -*-
"""世界空间分层索引。粗块、原始块与加载请求均可脱离 QWidget 使用。"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType
from typing import Mapping

import numpy as np

from .camera import Camera, Vec3, _vector
from .model import _integer, _key, _unique


def _box(value):
    lo, hi = value
    lo, hi = _vector(lo), _vector(hi)
    if any(x > y for x, y in zip(lo, hi)):
        raise ValueError("bounds")
    return lo, hi


def _contains(bounds, points):
    return all(x-1.e-6 <= a <= b <= y+1.e-6 for x, y, a, b in zip(*bounds, *points))


@dataclass(frozen=True, slots=True)
class BlockInfo:
    """世界边界须覆盖全部子块。count 仅计本块，源总量由叶块求和。"""

    block_id: str
    bounds: tuple[Vec3, Vec3]
    count: int
    revision: int = 0
    parent: str | None = None
    error: float = 0.
    kind: str = "cloud"
    origin: Vec3 | None = None
    layer: str = ""
    digest: str = ""
    compressed_bytes: int = 0
    bytes_per_element: int = 0
    dependencies: tuple[str, ...] = ()

    def __post_init__(self):
        _key(self.block_id)
        if self.parent is not None:
            _key(self.parent)
        if (self.kind not in ("cloud", "gaussian") or not isfinite(self.error) or self.error < 0
                or not _integer(self.count) or not isinstance(self.digest, str)):
            raise ValueError("block")
        for n in (self.revision, self.compressed_bytes, self.bytes_per_element):
            _integer(n)
        if self.origin is not None:
            object.__setattr__(self, "origin", _vector(self.origin))
        object.__setattr__(self, "layer", _key(self.layer or self.kind))
        object.__setattr__(self, "bounds", _box(self.bounds))
        object.__setattr__(self, "dependencies", tuple(_key(k) for k in self.dependencies))

    @property
    def estimated_bytes(self):
        # 预留完整 XYZ、强度和 RGB 的七个 float32。缺列点块按实存储，预算仍取保守上界。
        return self.count * (max(self.bytes_per_element, 28) if self.kind == "cloud"
                             else self.bytes_per_element or 236)


@dataclass(frozen=True, slots=True)
class PagingPolicy:
    """字节为二进制单位，误差以物理像素计。误差设 0 强制采用叶块。"""

    resident_bytes: int = 512 << 20
    dynamic_reserve: int = 16 << 20
    upload_bytes: int = 4 << 20
    upload_ns: int = 500_000
    max_pending: int = 16
    request_ns: int = 10_000_000_000
    error_px: float = 2.
    hysteresis: float = .2
    near_distance: float = 0.
    prefetch_bytes: int = 0

    def __post_init__(self):
        if _integer(self.prefetch_bytes, "prefetch_bytes") > self.available:
            raise ValueError("prefetch_bytes")
        for n in (self.resident_bytes, self.upload_bytes, self.upload_ns, self.request_ns, self.max_pending):
            if not _integer(n):
                raise ValueError("budget")
        if (_integer(self.dynamic_reserve) >= self.resident_bytes or self.max_pending > 4096 or self.upload_bytes < 28
                or not 0 <= self.hysteresis < 1 or not isfinite(self.error_px) or self.error_px < 0
                or not isfinite(self.near_distance) or self.near_distance < 0):
            raise ValueError("policy")

    @property
    def available(self):
        return self.resident_bytes - self.dynamic_reserve


@dataclass(frozen=True, slots=True)
class BlockRequest:
    """只认本次请求和固定的时空上下文。完成或取消后令牌立即失效。"""

    serial: int
    info: BlockInfo
    scope: tuple
    scene_revision: int
    index_version: int
    generation: int
    camera_revision: int
    viewport: tuple
    deadline_ns: int


@dataclass(frozen=True, slots=True)
class PagePlan:
    """请求优先级、当前覆盖、完整精度需求与空洞是不同的统计量。"""

    wanted: tuple[str, ...]
    display: tuple[str, ...]
    target: tuple[str, ...]
    holes: tuple[str, ...]
    refined: frozenset[str]
    protected: frozenset[str]
    coarse: tuple[str, ...]
    prefetch: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class SceneIndex:
    """单地图修订下的分层索引，version 独立于场景和几何版本。"""

    blocks: tuple[BlockInfo, ...]
    version: int = 0
    frame_id: str = "map"
    by_id: Mapping = field(init=False, repr=False)
    roots: tuple = field(init=False, repr=False)
    children: Mapping = field(init=False, repr=False)
    levels: Mapping = field(init=False, repr=False)
    count: int = field(init=False)
    _centers: np.ndarray = field(init=False, repr=False)
    _half: np.ndarray = field(init=False, repr=False)
    _has_gaussians: bool = field(init=False, repr=False)

    def __post_init__(self):
        _integer(self.version)
        _key(self.frame_id)
        items = _unique(self.blocks, BlockInfo, "block_id")
        lookup = {b.block_id: b for b in items}
        kids = {key: [] for key in lookup}
        roots = []
        for b in items:
            if b.parent is None:
                roots.append(b.block_id)
            else:
                parent = lookup.get(b.parent)
                if (parent is None or parent.layer != b.layer or parent.kind != b.kind
                        or not _contains(parent.bounds, b.bounds) or parent.error < b.error):
                    raise ValueError("parent")
                kids[b.parent].append(b.block_id)
            if len(set(b.dependencies)) != len(b.dependencies) or any(k not in lookup for k in b.dependencies):
                raise ValueError("dependency")
        levels = {}

        def visit(key, depth):
            if key in levels or depth > 64:
                raise ValueError("depth")
            levels[key] = depth
            for child in kids[key]:
                visit(child, depth+1)

        for root in roots:
            visit(root, 0)
        del visit
        if len(levels) != len(items):
            raise ValueError("cycle")
        visited, chain = set(), set()

        def dependencies(key):
            if key in chain or len(chain) > 64:
                raise ValueError("dependency")
            if key not in visited:
                chain.add(key)
                for other in lookup[key].dependencies:
                    dependencies(other)
                chain.remove(key)
                visited.add(key)

        for b in items:
            dependencies(b.block_id)
        del dependencies
        boxes = np.asarray([b.bounds for b in items], dtype=float).reshape(-1, 2, 3)
        centers = boxes[:, 0]*.5+boxes[:, 1]*.5
        half = boxes[:, 1]*.5-boxes[:, 0]*.5
        centers.flags.writeable = half.flags.writeable = False
        object.__setattr__(self, "_centers", centers)
        object.__setattr__(self, "_half", half)
        object.__setattr__(self, "_has_gaussians", any(b.kind == "gaussian" for b in items))
        object.__setattr__(self, "blocks", items)
        object.__setattr__(self, "roots", tuple(roots))
        object.__setattr__(self, "levels", MappingProxyType(levels))
        object.__setattr__(self, "by_id", MappingProxyType(lookup))
        object.__setattr__(self, "children", MappingProxyType({k: tuple(v) for k, v in kids.items()}))
        object.__setattr__(self, "count", sum(b.count for b in items if not kids[b.block_id]))

    def bounds(self, hidden=()):
        boxes = [self.by_id[k].bounds for k in self.roots if self.by_id[k].layer not in hidden]
        if boxes:
            a = np.asarray(boxes, dtype=float)
            return tuple(a[:, 0].min(axis=0)), tuple(a[:, 1].max(axis=0))
        return None

    def invalidated(self, previous):
        """单块更新向上失效粗表示，并传播显式依赖，保留不相关叶块。"""
        changed = {key for key, old in previous.by_id.items() if self.by_id.get(key) != old}
        changed.update(self.by_id.keys()-previous.by_id.keys())
        users = {}
        for index in (self, previous):
            for info in index.blocks:
                if info.parent is not None:
                    users.setdefault(info.block_id, set()).add(info.parent)
                for key in info.dependencies:
                    users.setdefault(key, set()).add(info.block_id)
        todo = list(changed)
        while todo:
            for user in users.get(todo.pop(), ()):
                if user not in changed:
                    todo.append(user)
                    changed.add(user)
        return frozenset(changed)

    def plan(self, camera: Camera, resident=(), *, dpr=1., policy=PagingPolicy(), hidden=(),
             refined=(), pinned=(), hotspots=(), pad=0., realtime=False, pressure=0):
        """保守视锥裁剪，进入与退出阈值分离，同一区域不混画父子两份几何。"""
        if not isfinite(dpr) or dpr <= 0 or not isfinite(pad) or pad < 0:
            raise ValueError("viewport")
        axes = np.asarray(camera.basis[:2])
        offsets = self._centers-camera.center
        dist = np.abs(offsets @ axes.T) - self._half @ np.abs(axes.T)
        mask = np.all(dist*camera.scale <= (np.array((camera.width, camera.height))*.5+pad), axis=1)
        visible = {self.blocks[i].block_id for i in np.flatnonzero(mask) if self.blocks[i].layer not in hidden}
        hot = set(pinned) & self.by_id.keys()
        for point in hotspots:
            delta = np.maximum(np.abs(self._centers-_vector(point))-self._half, 0)
            nearby = np.einsum("ij,ij->i", delta, delta) <= policy.near_distance**2
            hot.update(self.blocks[i].block_id for i in np.flatnonzero(nearby))
        for key in tuple(hot):
            while (key := self.by_id[key].parent) is not None:
                hot.add(key)
        keep = set(pinned) & self.by_id.keys()
        resident, refined = set(resident), set(refined)
        preferred = set()
        required, target, coarse, holes, wanted, priority = set(), [], [], [], {}, {}
        distances = np.einsum("ij,ij->i", offsets, offsets)
        for i in np.flatnonzero(mask):
            key = self.blocks[i].block_id
            b = self.by_id[key]
            priority[key] = (key not in hot, self.levels[key], -b.error, float(distances[i]), key)

        def require(key):
            if key not in required:
                required.add(key)
                for other in self.by_id[key].dependencies:
                    require(other)
                if key not in resident:
                    wanted[key] = None

        complete = {}

        def available(key):
            if key not in complete:
                complete[key] = key in resident and all(available(k) for k in self.by_id[key].dependencies)
            return complete[key]

        def visit(key):
            b = self.by_id[key]
            children = tuple(c for c in self.children[key] if c in visible)
            threshold = policy.error_px * (1-policy.hysteresis if key in refined else 1+policy.hysteresis)
            if realtime and key not in hot:
                threshold *= 2**min(4, max(0, pressure))
            split = children and (not threshold or key in hot or b.error*camera.scale*dpr > threshold)
            require(key)
            ready = available(key)
            if ready and (b.parent is None or key in hot):
                keep.add(key)
            if split:
                preferred.add(key)
                pending_holes = len(holes)
                pending_coarse = len(coarse)
                result = []
                for child in children:
                    result.extend(visit(child))
                if len(holes) == pending_holes:
                    return result
                if ready:
                    del holes[pending_holes:]
                    del coarse[pending_coarse:]
                    coarse.append(key)
                    return [key]
                return result
            target.append(key)
            if ready:
                return [key]
            holes.append(key)
            return []

        display = []
        for key in self.roots:
            if key in visible:
                display.extend(visit(key))
        for key in keep:
            require(key)
        keep.update(display)
        todo = list(keep)
        while todo:
            for dependency in self.by_id[todo.pop()].dependencies:
                if dependency not in keep:
                    keep.add(dependency)
                    todo.append(dependency)
        # 依赖优先于调用者。对同级请求按热区、误差、距离和稳定 ID 排序。
        ordered = {}

        def enqueue(key):
            if key not in ordered and key in wanted:
                for dep in self.by_id[key].dependencies:
                    enqueue(dep)
                ordered[key] = None

        for key in sorted(wanted, key=lambda k: priority.get(k, (False, -1, 0., 0., k))):
            enqueue(key)
        # 已有的可见页、依赖和待精化页优先占用空间，再利用余量保留视野外的父层。
        # 顺序固定，避免预算恰好不够覆盖全图时，每次平移都替换全部低分辨率页。
        extra = []
        if policy.prefetch_bytes and not (realtime and pressure):
            budget = min(policy.prefetch_bytes,
                         policy.available - sum(self.by_id[k].estimated_bytes for k in required))
            for key in self.roots:
                if budget <= 0:
                    break
                if key in required or not self.children[key] or self.by_id[key].layer in hidden:
                    continue
                group, stack = set(), [key]
                while stack:
                    k = stack.pop()
                    if k not in required and k not in group:
                        group.add(k)
                        stack.extend(self.by_id[k].dependencies)
                cost = sum(self.by_id[k].estimated_bytes for k in group)
                if cost > budget:
                    continue
                budget -= cost
                require(key)
                keep.update(group)
                extra.append(key)
                enqueue(key)
        # 递归闭包会持有自身及本轮的可见集、驻留集和依赖表。解除自引用后即可随调用释放。
        del require, visit, available, enqueue
        return PagePlan(tuple(ordered), tuple(display), tuple(target), tuple(holes),
                        frozenset(preferred), frozenset(keep), tuple(coarse), tuple(extra))
