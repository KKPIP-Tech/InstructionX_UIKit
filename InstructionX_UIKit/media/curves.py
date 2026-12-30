# -*- coding: utf-8 -*-
"""单个参数的有序关键点、三次曲线取样和保持形状的插点。"""

from bisect import bisect_left
from dataclasses import dataclass, replace
from math import isfinite

from .edits import identity
from .parameters import ClipParameter
from .sequence import EditConflict
from .timing import rational


@dataclass(frozen=True, slots=True)
class Keyframe:
    """控制柄为相对端点的时间差和值差，interpolation 只控制出侧。"""

    id: str
    frame: int
    value: float
    interpolation: str = "linear"
    incoming: tuple = (0., 0.)
    outgoing: tuple = (0., 0.)
    linked: bool = False

    def __post_init__(self):
        for k in ("incoming", "outgoing"):
            h = tuple(map(float, getattr(self, k)))
            if len(h) != 2 or not all(map(isfinite, h)):
                raise EditConflict("handle", self.id)
            object.__setattr__(self, k, h)
        if not self.id or type(self.frame) is not int or not isfinite(self.value):
            raise EditConflict("key", self.id)
        if self.interpolation not in ("hold", "linear", "bezier") or self.incoming[0] > 0 or self.outgoing[0] < 0:
            raise EditConflict("handle", self.id)

    def handle(self, side):
        dx, dy = getattr(self, side)
        return self.frame+dx, self.value+dy


def _lerp(a, b, t):
    return (a[0]+t*(b[0]-a[0]), a[1]+t*(b[1]-a[1]))


def _delta(a, b):
    return a[0]-b[0], a[1]-b[1]


def split_bezier(points, t):
    """按曲线参数细分，返回带共享端点的两段。"""
    a, b, c, d = points
    ab, bc, cd = _lerp(a, b, t), _lerp(b, c, t), _lerp(c, d, t)
    l, r = _lerp(ab, bc, t), _lerp(bc, cd, t)
    m = _lerp(l, r, t)
    return (a, ab, l, m), (m, r, cd, d)


def _controls(a, b):
    return ((a.frame, a.value), a.handle("outgoing"),
            b.handle("incoming"), (b.frame, b.value))


def _solve(points, frame):
    """对单调的时间分量二分反解，竖直切线无需除以导数。"""
    lo, hi = 0., 1.
    for _ in range(54):
        t = (lo+hi)*.5
        a, b, c, d = points
        s = 1.-t
        x = s*s*s*a[0]+3*s*s*t*b[0]+3*s*t*t*c[0]+t*t*t*d[0]
        if x == frame:
            return t
        if x < frame:
            lo = t
        else:
            hi = t
    return (lo+hi)*.5


@dataclass(frozen=True, slots=True)
class KeyCurve:
    """宿主参数、局部键及到项目帧的映射。多段源可用 segment_id 指定具体分段。"""

    object_id: str
    parameter: ClipParameter
    keys: tuple[Keyframe, ...] = ()
    base: float = 0.
    time_domain: str = "project"
    origin: int = 0
    source_in: float = 0
    speed: float = 1
    segment_id: str = ""

    def __post_init__(self):
        keys = tuple(sorted(self.keys, key=lambda k: k.frame))
        if not self.object_id or self.time_domain not in ("project", "clip", "source"):
            raise EditConflict("domain", self.object_id)
        if self.time_domain == "source" and self.speed == 0:
            raise EditConflict("domain", self.object_id)
        if len(set(k.id for k in keys)) != len(keys):
            raise EditConflict("duplicate", self.object_id)
        if not keys and not self.parameter.validate(self.base):
            raise EditConflict("bounds", self.object_id)
        for k in keys:
            if not self.parameter.validate(k.value):
                raise EditConflict("bounds", k.id)
        for a, b in zip(keys, keys[1:]):
            if a.frame == b.frame:
                raise EditConflict("collision", b.id)
            if a.interpolation == "bezier" and a.frame+a.outgoing[0] > b.frame+b.incoming[0]+1e-10:
                raise EditConflict("handle", a.id)
        object.__setattr__(self, "keys", keys)

    def project_at(self, frame):
        if self.time_domain == "clip":
            return self.origin+frame
        if self.time_domain == "source":
            return self.origin+(rational(frame)-rational(self.source_in))/rational(self.speed)
        return frame

    def local_at(self, project):
        if self.time_domain == "clip":
            return project-self.origin
        if self.time_domain == "source":
            return rational(self.source_in)+(project-self.origin)*rational(self.speed)
        return project

    def sample(self, frame):
        """在本参数时域取值。缩放与显示抽样不会改变结果。"""
        if not self.keys:
            return self.base
        i = bisect_left(self.keys, frame, key=lambda k: k.frame)
        if i == 0:
            return self.keys[0].value
        if i == len(self.keys):
            return self.keys[-1].value
        l, r = self.keys[i-1:i+1]
        if frame == r.frame:
            return r.value
        if l.interpolation == "hold":
            return l.value
        if l.interpolation == "linear":
            return float(l.value+(frame-l.frame)/(r.frame-l.frame)*(r.value-l.value))
        points = _controls(l, r)
        return split_bezier(points, _solve(points, frame))[0][-1][1]

    def insert(self, frame, *, key_id=None, value=None, interpolation=None):
        self._check()
        i = bisect_left(self.keys, frame, key=lambda k: k.frame)
        if i < len(self.keys) and self.keys[i].frame == frame:
            return self, self.keys[i].id
        keys = list(self.keys)
        kind = keys[i-1].interpolation if i else "linear"
        point = Keyframe(key_id or identity(), frame, self.sample(frame) if value is None else value,
                         interpolation or kind)
        if 0 < i < len(keys) and kind == "bezier":
            a, b = keys[i-1], keys[i]
            points = _controls(a, b)
            left, right = split_bezier(points, _solve(points, frame))
            keys[i-1] = replace(a, outgoing=_delta(left[1], left[0]))
            keys[i] = replace(b, incoming=_delta(right[2], right[3]))
            point = replace(point, incoming=_delta(left[2], left[3]),
                            outgoing=_delta(right[1], right[0]), linked=True)
        keys.insert(i, point)
        return replace(self, keys=tuple(keys)), point.id

    def _check(self):
        if self.parameter.read_only:
            raise EditConflict("readonly", self.parameter.path)

    def move(self, ids, delta, amount):
        self._check()
        selected = set(ids)
        if not selected or selected-set(k.id for k in self.keys):
            raise EditConflict("missing")
        amount = round(amount/self.parameter.step)*self.parameter.step
        keys = tuple(replace(k, frame=k.frame+delta, value=k.value+amount) if k.id in selected else k
                     for k in self.keys)
        if any(a.frame >= b.frame for a, b in zip(keys, keys[1:])):
            raise EditConflict("collision")
        return replace(self, keys=keys)

    def update(self, key, **fields):
        self._check()
        if not any(k.id == key for k in self.keys):
            raise EditConflict("missing", key)
        return replace(self, keys=tuple(replace(k, **fields) if k.id == key else k for k in self.keys))

    def tangent(self, key, side, dx, dy):
        self._check()
        if side not in ("incoming", "outgoing"):
            raise EditConflict("handle", key)
        point = next((k for k in self.keys if k.id == key), None)
        if point is None:
            raise EditConflict("missing", key)
        other = "outgoing" if side == "incoming" else "incoming"
        fields = {side: (dx, dy)}
        if point.linked:
            old = getattr(point, other)
            distance = abs(old[0]) if old[0] else abs(dx)
            factor = distance/abs(dx) if dx else 1.
            fields[other] = -dx*factor, -dy*factor
        return self.update(key, **fields)

    def remove(self, ids):
        self._check()
        keys = tuple(k for k in self.keys if k.id not in ids)
        return replace(self, keys=keys, base=self.keys[0].value if not keys and self.keys else self.base)
