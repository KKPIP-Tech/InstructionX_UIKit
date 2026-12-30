# -*- coding: utf-8 -*-
"""空间音频的归一化坐标、透视平面反解和整组约束。不计算混音系数。"""

from dataclasses import dataclass, replace
from math import cos, isfinite, radians, sin

from .sequence import EditConflict


def _point(position):
    xyz = tuple(map(float, position))
    if len(xyz) != 3 or not (-1 <= xyz[0] <= 1 and -1 <= xyz[1] <= 1 and 0 <= xyz[2] <= 1):
        raise EditConflict("position")
    return xyz


@dataclass(frozen=True, slots=True)
class SoundObject:
    """声对象以右、前、上为正。轨迹点按项目帧号和三维位置成对提供。"""

    id: str
    xyz: tuple
    name: str = ""
    version: int = 0
    locked: bool = False
    spread: float = 0
    gain_db: float = 0
    trajectory: tuple = ()

    def __post_init__(self):
        if not self.id or not isinstance(self.id, str) or type(self.version) is not int or self.version < 0:
            raise EditConflict("object", self.id)
        if not 0 <= self.spread <= 1 or not isfinite(self.gain_db):
            raise EditConflict("value", self.id)
        object.__setattr__(self, "xyz", _point(self.xyz))
        points = tuple(self.trajectory)
        if any(type(n) is not int or (i and n <= points[i-1][0]) for i, (n, _) in enumerate(points)):
            raise EditConflict("trajectory", self.id)
        if points:
            object.__setattr__(self, "trajectory", tuple((n, _point(xyz)) for n, xyz in points))


@dataclass(frozen=True, slots=True)
class SoundProjection:
    """俯视、正视、透视共用同一位置。透视操作平面固定通过抓取时的主对象。"""

    kind: str = "xy"
    plane: str | None = None
    elevation: float = 32

    def __post_init__(self):
        if (self.kind not in ("xy", "xz", "perspective") or self.plane not in (None, "xy", "xz", "yz")
                or not -90 <= self.elevation <= 90):
            raise EditConflict("projection")

    def project(self, xyz, origin, scale):
        x, y, z = xyz
        if self.kind == "xz":
            y = z-.5
        elif self.kind == "perspective":
            s, c = sin(radians(self.elevation)), cos(radians(self.elevation))
            depth = 4+y*c-(z-.5)*s
            x, y = x*4/depth, (y*s+(z-.5)*c)*4/depth
        return origin[0]+x*scale, origin[1]-y*scale

    def unproject(self, pos, anchor, origin, scale):
        """返回未钳制的位置。平行、交点在相机后或没有操作平面时返回 None。"""
        if scale <= 0:
            return None
        u, v = (pos[0]-origin[0])/scale, (origin[1]-pos[1])/scale
        if self.kind == "xy":
            return u, v, anchor[2]
        if self.kind == "xz":
            return u, anchor[1], v+.5
        if not self.plane:
            return None
        s, c = sin(radians(self.elevation)), cos(radians(self.elevation))
        eye = (0., -4*c, .5+4*s)
        ray = (u, 4*c+v*s, -4*s+v*c)
        axis = {"xy": 2, "xz": 1, "yz": 0}[self.plane]
        if abs(ray[axis]) < 1e-5:
            return None
        t = (anchor[axis]-eye[axis])/ray[axis]
        if t <= 0 or not isfinite(t):
            return None
        return tuple(anchor[i] if i == axis else eye[i]+ray[i]*t for i in range(3))


def move_sound_objects(objects, delta):
    """各轴先求可移动区间交集，再统一移动。不会在边缘挤压对象间距。"""
    items = tuple(objects)
    if not items or len({o.id for o in items}) != len(items):
        raise EditConflict("selection")
    if any(o.locked for o in items):
        raise EditConflict("locked")
    if len(delta) != 3 or not all(map(isfinite, delta)):
        raise EditConflict("position")
    steps = []
    for i in range(3):
        low = (0 if i == 2 else -1)-min(o.xyz[i] for o in items)
        high = 1-max(o.xyz[i] for o in items)
        steps.append(min(high, max(low, delta[i])))
    return tuple(replace(o, xyz=tuple(o.xyz[i]+steps[i] for i in range(3))) for o in items)
