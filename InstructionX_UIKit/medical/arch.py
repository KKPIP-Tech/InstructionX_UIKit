# -*- coding: utf-8 -*-
"""曲面重建的世界坐标折线、连续横断面基和可逆范围。"""

from dataclasses import dataclass, field, replace
from math import isfinite

import numpy as np

from .models import DocumentRef, readonly
from .source import MedicalError


def _coordinates(value):
    try:
        a = np.asarray(value, float)
    except (TypeError, ValueError, OverflowError):
        raise MedicalError("arch.point") from None
    if a.shape != (3,) or not np.isfinite(a).all():
        raise MedicalError("arch.point")
    return a


def _cross(a, b):
    return a[..., 0]*b[..., 1] - a[..., 1]*b[..., 0]


def _intersects(p, tol):
    """排除相邻边的共享端点，检查非相邻线段相交和共线重叠。"""
    i, j = np.triu_indices(len(p)-1, 2)
    a, b, c, d = p[i], p[i+1], p[j], p[j+1]
    close = np.all(np.maximum(np.minimum(a,b), np.minimum(c,d)) <=
                   np.minimum(np.maximum(a,b), np.maximum(c,d)) + tol, axis=1)
    if not close.any():
        return False
    a, b, c, d = a[close], b[close], c[close], d[close]

    def straddles(a, b, c, d):
        u, v = _cross(b-a, c-a), _cross(b-a, d-a)
        error = np.linalg.norm(b-a, axis=1)*tol
        return (np.minimum(u, v) <= error) & (np.maximum(u, v) >= -error)

    return bool((straddles(a, b, c, d) & straddles(c, d, a, b)).any())


@dataclass(frozen=True, slots=True, eq=False)
class ArchPath:
    """同一参考空间的平面路径。up 指向展开图上方，截面横轴为 up 叉乘前进方向。"""

    ref: DocumentRef
    points: np.ndarray
    up: np.ndarray
    revision: int
    distances: np.ndarray = field(init=False, repr=False)
    normals: np.ndarray = field(init=False, repr=False)
    _basis: np.ndarray = field(init=False, repr=False)
    _plane: np.ndarray = field(init=False, repr=False)
    _tol: float = field(init=False, repr=False)

    def __post_init__(self):
        if not isinstance(self.ref, DocumentRef) or type(self.revision) is not int or self.revision < 0:
            raise MedicalError("arch.binding")
        try:
            p = readonly(self.points, dtype=float)
        except (TypeError, ValueError, OverflowError):
            raise MedicalError("arch.point") from None
        if p.ndim != 2 or p.shape[1] != 3 or not 2 <= len(p) <= 256 or not np.isfinite(p).all():
            raise MedicalError("arch.point")
        up = _coordinates(self.up)
        mag = np.linalg.norm(up)
        if not isfinite(mag) or mag <= 1.e-12:
            raise MedicalError("arch.axis")
        up = up/mag
        delta = np.diff(p, axis=0)
        lengths = np.linalg.norm(delta, axis=1)
        length = float(lengths.sum())
        tol = max(1.e-9, length*1.e-8)
        if not isfinite(length) or lengths.min() <= tol:
            raise MedicalError("arch.duplicate")
        if np.abs((p-p[0]) @ up).max() > tol:
            raise MedicalError("arch.plane")
        tangent = delta/lengths[:, None]
        side = np.cross(up, tangent)
        basis = np.stack((tangent[0], side[0]), axis=1)
        plane = (p-p[0]) @ basis
        normals = np.vstack((side[0], side[:-1]+side[1:], side[-1]))
        norms = np.linalg.norm(normals, axis=1)
        if norms.min() < 1.e-6 or _intersects(plane, tol):
            raise MedicalError("arch.ambiguous")
        distances = np.r_[0., np.cumsum(lengths)]
        if np.any(np.diff((distances/distances[-1]).astype(np.float32)) <= 0):
            raise MedicalError("arch.duplicate")
        for name, data in (("points", p), ("up", up), ("normals", normals/norms[:, None]),
                           ("distances", distances), ("_basis", basis), ("_plane", plane)):
            object.__setattr__(self, name, readonly(data))
        object.__setattr__(self, "_tol", tol)

    @property
    def length(self):
        return float(self.distances[-1])

    def moved(self, index, point):
        """返回新修订。移动失败时不改变原路径。"""
        if type(index) is not int or not 0 <= index < len(self.points):
            raise MedicalError("arch.index")
        points = self.points.copy()
        points[index] = _coordinates(point)
        return replace(self, points=points, revision=self.revision+1)

    def sample(self, distance):
        """给定世界弧长或其数组，返回中心点与连续的横断面单位横轴。"""
        s = np.asarray(distance, float)
        if not np.isfinite(s).all() or np.any((s < 0.) | (s > self.length)):
            raise MedicalError("arch.range")
        i = np.clip(np.searchsorted(self.distances, s, side="right")-1, 0, len(self.points)-2)
        f = ((s-self.distances[i])/(self.distances[i+1]-self.distances[i]))[..., None]
        n = self.normals[i]*(1.-f)+self.normals[i+1]*f
        return (self.points[i]*(1.-f)+self.points[i+1]*f,
                n/np.linalg.norm(n, axis=-1, keepdims=True))

    def world(self, distance, elevation=0., offset=0.):
        """从弧长、朝上高度及横断面有符号偏移回到原世界坐标。"""
        s, h, d = _coordinates((distance, elevation, offset))
        p, n = self.sample(s)
        return p + self.up*h + n*d

    def locate(self, world, *, max_offset=0.):
        """求所有位于横断面半宽内的逆解。端点重合只计一次，多解不自动择近。"""
        if not isfinite(max_offset) or max_offset < 0:
            raise MedicalError("arch.range")
        point = _coordinates(world)-self.points[0]
        height = float(point @ self.up)
        q = point @ self._basis-self._plane[:-1]
        v = np.diff(self._plane, axis=0)
        n = self.normals @ self._basis
        w = np.diff(n, axis=0)
        n = n[:-1]
        # 未归一化的法向与点到路径的方向共线，解线段局部参数 f 的二次方程。
        a, b, c = -_cross(v, w), _cross(q, w)-_cross(v, n), _cross(q, n)
        small = self._tol*1.e-4
        linear = np.abs(a) < small
        singular = linear & (np.abs(b) < small) & (np.abs(c) <= self._tol)
        if singular.any():
            nearest = np.clip((q*v).sum(axis=1)/(v*v).sum(axis=1), 0., 1.)
            if np.any(singular & (np.linalg.norm(q-v*nearest[:, None], axis=1) <= max_offset+self._tol)):
                raise MedicalError("arch.ambiguous")
        disc = b*b-4.*a*c
        # 采用同号相加避免一根在接近端点时丢失精度。
        g = -.5*(b+np.copysign(np.sqrt(np.maximum(disc, 0.)), b))
        with np.errstate(divide="ignore", invalid="ignore"):
            roots = (np.where(linear, -c/b, g/a), np.where(linear, np.nan, c/g))
        result = []
        for roots_i in roots:
            ok = (linear | (disc >= -small*small)) & (roots_i >= -1.e-8) & (roots_i <= 1.+1.e-8)
            for i in np.flatnonzero(ok):
                f = float(np.clip(roots_i[i], 0., 1.))
                normal = n[i]+w[i]*f
                normal /= np.linalg.norm(normal)
                d = q[i]-v[i]*f
                offset = float(d @ normal)
                if abs(offset) > max_offset+self._tol or np.linalg.norm(d-normal*offset) > self._tol:
                    continue
                s = float((1.-f)*self.distances[i]+f*self.distances[i+1])
                if result and abs(result[0][0]-s) > self._tol:
                    raise MedicalError("arch.ambiguous")
                result.append((s, height, offset))
        if not result:
            raise MedicalError("arch.range")
        return result[0]
