# -*- coding: utf-8 -*-
"""同一时钟、同一修订内的刚体坐标链。四元数按 xyzw 排列。"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, replace
from math import acos, hypot, sin
from typing import Iterable

import numpy as np

from .camera import Vec3, _vector


def normalized_quaternion(value):
    q = _vector(value, 4)
    size = hypot(*q)
    if size <= 1.e-12:
        raise ValueError("quaternion")
    return tuple(x/size for x in q)


def rotation_matrix(q):
    x, y, z, w = q
    return np.array((
        (1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
        (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
        (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y))))


def slerp(a, b, t):
    dot = sum(x*y for x, y in zip(a, b))
    if dot < 0:
        b = tuple(-v for v in b)
        dot = -dot
    if dot > .9995:
        return normalized_quaternion(x + (y-x)*t for x, y in zip(a, b))
    angle = acos(dot)
    return tuple((sin((1-t)*angle)*x + sin(t*angle)*y)/sin(angle) for x, y in zip(a, b))


@dataclass(frozen=True, slots=True)
class Pose:
    """局部坐标到父坐标的刚体变换。"""

    translation: Vec3 = (0., 0., 0.)
    rotation: tuple[float, float, float, float] = (0., 0., 0., 1.)

    def __post_init__(self):
        object.__setattr__(self, "translation", _vector(self.translation))
        object.__setattr__(self, "rotation", normalized_quaternion(self.rotation))

    @classmethod
    def from_matrix(cls, matrix):
        m = np.asarray(matrix, dtype=float)
        if m.shape != (4, 4) or not np.isfinite(m).all() or not np.allclose(m[3], (0, 0, 0, 1)):
            raise ValueError("matrix")
        r = m[:3, :3]
        if (not np.allclose(r.T @ r, np.eye(3), atol=1.e-5)
                or abs(np.linalg.det(r)-1) > 1.e-5):
            raise ValueError("rotation")
        # 以四元数绝对值最大的分量为基准，半周旋转不除以接近零的 w。
        a, b, c = np.diag(r)
        t = np.array((1+a-b-c, 1-a+b-c, 1-a-b+c, 1+a+b+c))
        i = int(np.argmax(t))
        xy, xz, yz = r[0, 1]+r[1, 0], r[0, 2]+r[2, 0], r[1, 2]+r[2, 1]
        xw, yw, zw = r[2, 1]-r[1, 2], r[0, 2]-r[2, 0], r[1, 0]-r[0, 1]
        q = ((t[0], xy, xz, xw), (xy, t[1], yz, yw),
             (xz, yz, t[2], zw), (xw, yw, zw, t[3]))[i]
        return cls(tuple(m[:3, 3]), q)

    def matrix(self):
        m = np.eye(4)
        m[:3, :3] = rotation_matrix(self.rotation)
        m[:3, 3] = self.translation
        return m

    def interpolate(self, other, fraction):
        if not 0 <= fraction <= 1:
            raise ValueError("fraction")
        return Pose(tuple(x+(y-x)*fraction for x, y in zip(self.translation, other.translation)),
                    slerp(self.rotation, other.rotation, fraction))


@dataclass(frozen=True, slots=True)
class TransformSample:
    """单条父子边，不允许跨回环插值。静态边与动态边不能混用。"""

    parent: str
    child: str
    stamp_ns: int
    pose: Pose
    static: bool = False

    def __post_init__(self):
        if (not all(isinstance(k, str) and k.strip() for k in (self.parent, self.child))
                or self.parent == self.child or not isinstance(self.pose, Pose)
                or type(self.stamp_ns) is not int or self.stamp_ns < 0):
            raise ValueError("transform")


class TransformTree:
    """在一个不可变样本集上做时间对齐，不外推或猜测缺失的坐标系。"""

    def __init__(self, samples: Iterable[TransformSample], *, root="map", gap_ns=100_000_000):
        if not isinstance(root, str) or not root or type(gap_ns) is not int or gap_ns <= 0:
            raise ValueError("root/gap")
        self.root = root
        self.gap_ns = gap_ns
        edges = {}
        for s in samples:
            if not isinstance(s, TransformSample) or s.child == root:
                raise ValueError("transform")
            rows = edges.setdefault(s.child, [])
            if rows and (rows[0].parent != s.parent or s.static or rows[0].static
                         or s.stamp_ns <= rows[-1].stamp_ns):
                raise ValueError("parent/order")
            rows.append(s)
        done = {root}
        for child in edges:
            chain = set()
            while child not in done and child in edges:
                if child in chain:
                    raise ValueError("cycle")
                chain.add(child)
                child = edges[child][0].parent
            done.update(chain)
        self._edges = {c: tuple(v) for c, v in edges.items()}
        self._times = {c: tuple(row.stamp_ns for row in v) for c, v in edges.items()}

    def _pose(self, frame, stamp):
        rows = self._edges.get(frame)
        if not rows:
            raise ValueError("missing_transform")
        if rows[0].static:
            return rows[0].pose
        i = bisect_left(self._times[frame], stamp)
        if i < len(rows) and rows[i].stamp_ns == stamp:
            return rows[i].pose
        if i == 0 or i == len(rows):
            raise ValueError("extrapolation")
        a, b = rows[i-1], rows[i]
        duration = b.stamp_ns-a.stamp_ns
        if duration > self.gap_ns:
            raise ValueError("gap")
        return a.pose.interpolate(b.pose, (stamp-a.stamp_ns)/duration)

    def matrix(self, frame: str, stamp_ns: int):
        if stamp_ns < 0:
            raise ValueError("stamp")
        result = np.eye(4)
        while frame != self.root:
            result = self._pose(frame, stamp_ns).matrix() @ result
            frame = self._edges[frame][0].parent
        return result

    def deskew(self, block, stamp_ns):
        """在工作线程批量对齐每点时差。没有时差时以整帧时刻转换。"""
        from .model import CloudBlock
        if not isinstance(block, CloudBlock):
            raise TypeError("block")
        world = block.world_xyz()
        if block.deskewed or block.time_offset_ns is None:
            transform = self.matrix(block.frame_id, stamp_ns)
            world = world @ transform[:3, :3].T + transform[:3, 3]
        else:
            # 对采样时刻分组，不按点创建对象；对有运动的每条边批量插值。
            stamps = block.time_offset_ns.astype(np.int64) + stamp_ns
            if np.any(stamps < 0):
                raise ValueError("stamp")
            child = block.frame_id
            while child != self.root:
                rows = self._edges.get(child)
                if not rows:
                    raise ValueError("missing_transform")
                if rows[0].static:
                    m = rows[0].pose.matrix()
                    world = world @ m[:3, :3].T + m[:3, 3]
                else:
                    world = self._batch(world, stamps, child, rows)
                child = rows[0].parent
        origin = world[0] if len(world) else (0., 0., 0.)
        return replace(block, xyz=world-origin, origin=origin, frame_id=self.root, deskewed=True)

    def _batch(self, world, stamps, child, rows):
        times = np.asarray(self._times[child], np.int64)
        if np.any((stamps < times[0]) | (stamps > times[-1])):
            raise ValueError("extrapolation")
        hi = np.searchsorted(times, stamps)
        lo = np.where(times[hi] == stamps, hi, hi-1)
        dt = times[hi]-times[lo]
        if (dt > self.gap_ns).any():
            raise ValueError("gap")
        t = ((stamps-times[lo])/np.maximum(dt, 1))[:, None]
        p = np.array([s.pose.translation for s in rows])
        q = np.array([s.pose.rotation for s in rows])
        a, b = q[lo], q[hi]
        dot = np.sum(a*b, axis=1, keepdims=True)
        b = np.where(dot < 0, -b, b)
        angle = np.arccos(np.clip(np.abs(dot), 0., 1.))
        # sinc 在夹角为零处连续。
        rot = ((1-t)*np.sinc((1-t)*angle/np.pi)*a + t*np.sinc(t*angle/np.pi)*b) / np.sinc(angle/np.pi)
        v, w = rot[:, :3], rot[:, 3:4]
        cross = np.cross(v, world)
        return world + 2*(w*cross + np.cross(v, cross)) + p[lo] + t*(p[hi]-p[lo])
