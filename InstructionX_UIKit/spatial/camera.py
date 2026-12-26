# -*- coding: utf-8 -*-
"""正交转台。坐标是视口内逻辑像素，所有手势均从按下时的相机计算。"""

from __future__ import annotations

from dataclasses import dataclass, replace
import math

import numpy as np

Vec3 = tuple[float, float, float]
Basis = tuple[Vec3, Vec3, Vec3]


def upright(azimuth: float, elevation: float) -> Basis:
    """按弧度定义右轴、上轴和指向观察者的轴。"""
    x, y = math.cos(azimuth), math.sin(azimuth)
    s, c = math.sin(elevation), math.cos(elevation)
    return (x, y, 0.), (-y * s, x * s, c), (y * c, -x * c, s)


def _vector(value, n=3):
    result = tuple(map(float, value))
    if len(result) != n or not all(map(math.isfinite, result)):
        raise ValueError("vector")
    return result


def _unit(v):
    size = math.hypot(*v)
    if not size:
        raise ValueError("axis")
    return tuple(t / size for t in v)


def _cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def _mix(a, b, k):
    return tuple(x + k*y for x, y in zip(a, b))


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


@dataclass(frozen=True, slots=True)
class Camera:
    """不可变相机。参考尺寸可按实际地图重设，跟随模式下 target 是相对位移。"""

    width: float
    height: float
    basis: Basis = upright(.57, .68)
    target: Vec3 = (0., 0., 1.65)
    zoom: float = 1.
    camera: int = 0
    pin: Vec3 | None = None
    robot_xy: tuple[float, float] = (0., 0.)
    span: tuple[float, float] = (24.8, 19.6)
    follow_offset: Vec3 = (0., 0., .54)
    robot_z: float = 0.

    def __post_init__(self):
        for key, n in (("target", 3), ("robot_xy", 2), ("span", 2), ("follow_offset", 3)):
            object.__setattr__(self, key, _vector(getattr(self, key), n))
        if self.pin is not None:
            object.__setattr__(self, "pin", _vector(self.pin))
        axes = tuple(_vector(axis) for axis in self.basis)
        if (len(axes) != 3 or any(abs(math.hypot(*v)-1) > 1e-7 for v in axes)
                or math.dist(_cross(*axes[:2]), axes[2]) > 1e-7
                or abs(_dot(*axes[:2])) > 1e-7):
            raise ValueError("basis")
        object.__setattr__(self, "basis", axes)
        if (self.camera not in (0, 1, 2) or not math.isfinite(self.robot_z)
                or not all(math.isfinite(x) and x > 0
                           for x in (self.width, self.height, self.zoom, *self.span))):
            raise ValueError("camera")

    @property
    def base_scale(self):
        return min(self.width/self.span[0], self.height/self.span[1])

    @property
    def scale(self):
        return self.zoom * self.base_scale

    @property
    def center(self) -> Vec3:
        if self.camera == 2:
            return _mix(self.target, (*self.robot_xy, self.robot_z), 1.)
        return self.target

    def resized(self, width, height):
        return replace(self, width=max(1, width), height=max(1, height))

    def view(self, mode: int) -> Camera:
        """切换自由、正上方或跟随预设。通用地图另用 fitted 确定范围。"""
        home = Camera(self.width, self.height, robot_xy=self.robot_xy, robot_z=self.robot_z,
                      span=self.span, follow_offset=self.follow_offset)
        if mode == 0:
            return home
        if mode == 1:
            scale = min(self.width/self.span[0], self.height/(self.span[1] * 16.4/19.6))
            return replace(home, camera=1, basis=upright(0., math.pi/2),
                           target=(0., 0., 0.), zoom=scale/self.base_scale)
        if mode == 2:
            return replace(home, camera=2, target=self.follow_offset, zoom=1.66)
        raise ValueError("mode")

    def fitted(self, lower, upper, margin=1.12) -> Camera:
        """以当前正交基包围场景，在改变视口尺寸后仍保持适配。"""
        lo, hi = np.asarray(lower, float), np.asarray(upper, float)
        if lo.shape != (3,) or hi.shape != (3,) or (lo > hi).any() or margin < 1:
            raise ValueError("bounds")
        dims = np.abs(self.basis[:2]) @ (hi - lo)
        span = np.maximum(dims * margin, max(float(dims.max()) * .01, 1e-6))
        return replace(self, span=tuple(span), target=tuple(lo + (hi-lo)*.5),
                       zoom=1., pin=None, camera=0 if self.camera == 2 else self.camera)

    def follow_xy(self, x, y):
        return replace(self, robot_xy=(x, y))

    def follow(self, position):
        x, y, z = position
        return replace(self, robot_xy=(x, y), robot_z=z)

    def with_pin(self, point):
        if point is None:
            return replace(self, pin=None)
        return replace(self, camera=0 if self.camera == 2 else self.camera,
                       target=self.center, pin=point)

    def project(self, point):
        delta = _mix(point, self.center, -1.)
        return (self.width*.5 + self.scale*_dot(self.basis[0], delta),
                self.height*.5 - self.scale*_dot(self.basis[1], delta))

    def depth(self, point):
        """深度值越大越靠近观察者。"""
        return _dot(self.basis[2], point)

    def ray(self, x, y):
        r, u, f = self.basis
        start = _mix(self.center, r, (x-self.width*.5)/self.scale)
        return _mix(start, u, (self.height*.5-y)/self.scale), f

    def ground(self, x, y, z=0.):
        start, direction = self.ray(x, y)
        if abs(direction[2]) <= .025:
            return None
        point = _mix(start, direction, (z-start[2])/direction[2])
        return point[0], point[1], z

    def orbit(self, dx, dy, gain=1):
        if gain not in (0, 1, 2):
            raise ValueError("gain")
        if not (dx or dy):
            return self
        g = (.6, 1., 1.55)[gain] * min(.0068, max(.0036, math.pi/self.height))
        # 倒置时仅在手势开始时判定方向，越过极点不会突然反转。
        yaw = dx*g if self.basis[1][2] < -1e-7 else -dx*g
        c, s = math.cos(yaw), math.sin(yaw)
        r, u, f = ((x*c-y*s, x*s+y*c, z) for x, y, z in self.basis)
        r = _unit(r)
        pitch = dy*g
        u = tuple(a*math.cos(pitch)-b*math.sin(pitch) for a, b in zip(u, f))
        f = _unit(_cross(r, u))
        basis = r, _cross(f, r), f
        pivot = self.pin or (self.follow_offset if self.camera == 2 else self.target)
        offset = _mix(self.target, pivot, -1.)
        target = pivot
        for src, dst in zip(self.basis, basis):
            target = _mix(target, dst, _dot(src, offset))
        return replace(self, target=target, basis=basis, camera=0 if self.camera == 1 else self.camera)

    def pan(self, dx, dy):
        target = _mix(self.target, self.basis[0], -dx/self.scale)
        return replace(self, target=_mix(target, self.basis[1], dy/self.scale))

    def zoom_at(self, factor, x, y):
        if not math.isfinite(factor) or factor <= 0:
            raise ValueError("factor")
        zoom = max(.12, min(32., self.zoom*factor))
        k = (1/self.zoom - 1/zoom)/self.base_scale
        target = _mix(self.target, self.basis[0], (x-self.width*.5)*k)
        return replace(self, zoom=zoom, target=_mix(target, self.basis[1], (self.height*.5-y)*k))

    def drag_zoom(self, dy, x, y):
        return self.zoom_at(math.exp(min(8., max(-8., -.008*dy))), x, y)

    def wheel(self, delta_y, x, y, delta_mode=0, ctrl=False, reverse=False):
        pixels = delta_y * (1., 32., self.height)[delta_mode]
        power = pixels * (.009 if ctrl else .0018) * (1 if reverse else -1)
        return self.zoom_at(math.exp(min(1.4, max(-1.4, power))), x, y)
