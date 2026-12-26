# -*- coding: utf-8 -*-
"""按同一相机快照拾取真实几何，量测结果保留坐标和数据来源。"""

from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .camera import Vec3


@dataclass(frozen=True, slots=True)
class Selection:
    source: str
    session: str
    epoch: int
    frame_id: str
    stamp_ns: int
    revision: int
    camera_revision: int
    layer: str
    object_id: str
    block_revision: int
    source_id: int | None
    point: Vec3
    snap: str
    attributes: tuple = ()
    approximate: bool = False
    dynamic: bool = False
    clock_id: str = "monotonic"

    @classmethod
    def at(cls, scene, frame, *args, **kwargs):
        return cls(scene.meta.source, scene.meta.session, scene.epoch, scene.fixed_frame,
                   kwargs.pop("stamp_ns", frame.stamp_ns), frame.revision, frame.camera_revision, *args,
                   clock_id=scene.clock_id, **kwargs)


@dataclass(frozen=True, slots=True)
class Measurement:
    start: Selection
    end: Selection
    unit: str = "m"

    def __post_init__(self):
        for key in ("source", "session", "epoch", "clock_id", "frame_id", "revision"):
            if getattr(self.start, key) != getattr(self.end, key):
                raise ValueError(key)
        if self.start.approximate or self.end.approximate:
            raise ValueError("approximate")

    @property
    def distance(self):
        return math.dist(self.start.point, self.end.point)

    @property
    def horizontal(self):
        return math.dist(self.start.point[:2], self.end.point[:2])

    @property
    def delta_z(self):
        return self.end.point[2] - self.start.point[2]


def pick_clouds(scene, frame, pos, radius, dpr):
    """筛除与屏幕选区不相交的块，只为命中样点取属性和源索引。"""
    camera = frame.camera
    diameter = frame.diameter/dpr
    pad = max(radius, diameter*.5)
    axes = np.asarray(camera.basis)
    xy = np.array(((pos[0]-camera.width*.5)/camera.scale,
                   (camera.height*.5-pos[1])/camera.scale))
    best, result = None, None
    for item in frame.clouds:
        lo, hi = item.bounds
        near = np.abs(axes[:2] @ ((lo+hi)*.5-camera.center)-xy)
        if (near > np.abs(axes[:2]) @ ((hi-lo)*.5) + pad/camera.scale).any():
            continue
        b = item.block
        rotation = axes @ item.rotation
        shift = axes @ (item.origin-camera.center)
        shift[:2] -= xy
        # 先投影一条横轴。保守余量覆盖坐标、方向与点积的单精度舍入，
        # 候选仍按双精度重新检验两轴和深度，保留同像素深度及原始行号。
        reach = np.max(np.abs(np.asarray(b.bounds)-b.origin), axis=0).sum()+abs(shift[0])
        limit = pad/camera.scale + (1.+reach)*1.e-6
        right = rotation[0].astype(np.float32)
        for start in range(0, len(b.xyz), 65536):
            chunk = b.xyz[start:start+65536]
            rows = None
            if len(chunk) >= 512 and reach < 1.e37:
                horizontal = chunk @ right
                horizontal += np.float32(shift[0])
                rows = np.flatnonzero(np.abs(horizontal) <= limit)
                if not len(rows):
                    continue
                chunk = chunk[rows]
            points = chunk @ rotation.T + shift
            dx = points[:, 0]*camera.scale
            dy = points[:, 1]*camera.scale
            ids = np.flatnonzero((np.abs(dx) <= pad) & (np.abs(dy) <= pad)
                                 & (np.abs(points[:, 2]-frame.middle) <= frame.far))
            if not len(ids):
                continue
            depth = points[ids, 2]
            dist = dx[ids]**2 + dy[ids]**2
            # 同一像素足迹先比可见深度；其余位置在容差内吸附最近样点。
            inside = np.maximum(abs(dx[ids]), abs(dy[ids])) <= diameter*.5
            rank = np.where(inside, 0., dist)
            order = ids if b.source_ids is None else b.source_ids[(ids if rows is None else rows[ids])+start]
            i = np.lexsort((order, dist, -depth, rank))[0]
            row = int(ids[i] if rows is None else rows[ids[i]])+start
            score = float(rank[i]), -float(depth[i]), float(dist[i]), b.block_id, b.source_id(row)
            if best is not None and best <= score:
                continue
            best = score
            attrs = []
            for name in ("intensity", "rgb", "ring", "label", "time_offset_ns"):
                column = getattr(b, name)
                if column is not None:
                    attrs.append((name, tuple(map(float, column[row])) if name == "rgb" else column[row].item()))
            result = Selection.at(scene, frame, b.layer, b.block_id, b.revision, b.source_id(row),
                                  tuple(map(float, item.world(row))), "point", tuple(attrs), item.approximate,
                                  dynamic=item.dynamic, stamp_ns=item.stamp_ns if item.dynamic else scene.stamp_ns)
    return result
