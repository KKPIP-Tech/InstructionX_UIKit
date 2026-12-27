# -*- coding: utf-8 -*-
"""网格源空间、分区变换和两级包围盒拾取。"""

from concurrent.futures import CancelledError
from dataclasses import dataclass
from itertools import product

import numpy as np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage

from ..documents import Mesh
from ..models import readonly
from ..source import MedicalError


def apply(matrix, points):
    return np.asarray(points) @ matrix[:3, :3].T + matrix[:3, 3]


def validate_pose(value):
    matrix = readonly(value, dtype=float, ndim=2)
    if (matrix.shape != (4, 4) or not np.isfinite(matrix).all() or
            not np.allclose(matrix[3], (0., 0., 0., 1.)) or
            not np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=1.e-6) or
            np.linalg.det(matrix[:3, :3]) < 0.):
        raise MedicalError("mesh.transform")
    return matrix


def _limits(vertices, stop=None):
    """在定长连续坐标列上做归约，限制大网格的额外内存。"""
    lo = hi = vertices[0]
    for start in range(0, len(vertices), 65536):
        if stop is not None and stop.is_set():
            raise CancelledError
        columns = np.ascontiguousarray(vertices[start:start+65536].T)
        lo = np.minimum(lo, columns.min(axis=1))
        hi = np.maximum(hi, columns.max(axis=1))
    return lo, hi


def corners(mesh):
    return np.asarray(list(product(*zip(*_limits(mesh.vertices)))))


def source_point(mesh, face, weights):
    if mesh.faces is None or type(face) is not int or not 0 <= face < len(mesh.faces):
        raise MedicalError("mesh.face")
    b = np.asarray(weights, float)
    if (b.shape != (3,) or not np.isfinite(b).all() or b.min() < -1.e-7 or
            b.max() > 1.+1.e-7 or not np.isclose(b.sum(), 1., atol=1.e-7, rtol=0.)):
        raise MedicalError("mesh.barycentric")
    triangle = mesh.vertices[mesh.faces[face]]
    if not np.any(np.cross(triangle[1]-triangle[0], triangle[2]-triangle[0])):
        raise MedicalError("mesh.degenerate")
    return b @ triangle


def _spread(v):
    v = v.astype(np.uint32) & 1023
    for shift, mask in ((16, 0x030000FF), (8, 0x0300F00F), (4, 0x030C30C3), (2, 0x09249249)):
        v = (v | (v << shift)) & mask
    return v


def _intersect(lo, hi, origin, direction):
    stable = np.where(abs(direction) < 1.e-14, 1.e-14, direction)
    a, b = (lo-origin)/stable, (hi-origin)/stable
    return np.maximum(a, b).min(axis=-1) >= np.maximum(np.minimum(a, b).max(axis=-1), 0.)


class FaceIndex:
    """按三角形质心空间顺序分块。每次只对命中包围盒的面解重心坐标。"""

    def __init__(self, mesh, *, stop=None):
        self.mesh = mesh
        f, v = mesh.faces, mesh.vertices
        if f is None or not len(f):
            raise MedicalError("mesh.faces")
        base, top = _limits(v, stop)
        scale = 1023/np.maximum(top-base, 1.e-12)
        n = len(f)
        codes = np.empty(n, dtype=np.uint32)
        for start in range(0, n, 65536):
            if stop is not None and stop.is_set():
                raise CancelledError
            section = slice(start, start+65536)
            # Mesh 已验证顶点索引。按三个顶点原顺序相加，保持 Morton 排序和重叠面选择。
            indices = np.ascontiguousarray(f[section].T, dtype=np.intp)
            first, second, third = np.take(v, indices, axis=0, mode="clip")
            first += second
            first += third
            first /= 3.
            centers = np.ascontiguousarray(first.T)
            centers -= base[:, None]
            centers *= scale[:, None]
            a, b, c = centers
            codes[section] = _spread(a) | _spread(b) << 1 | _spread(c) << 2
        if stop is not None and stop.is_set():
            raise CancelledError
        self.order = np.argsort(codes, kind="stable")
        self.stride = 128
        m = (n+self.stride-1)//self.stride
        self.lo = np.empty((m, 3))
        self.hi = np.empty((m, 3))
        for start in range(0, n, 65536):
            if stop is not None and stop.is_set():
                raise CancelledError
            faces = np.take(f, self.order[start:start+65536], axis=0, mode="clip")
            indices = faces.ravel().astype(np.intp, copy=False)
            points = np.take(v, indices, axis=0, mode="clip")
            chunks = np.arange(0, len(points), self.stride*3)
            i = start//self.stride
            self.lo[i:i+len(chunks)] = np.minimum.reduceat(points, chunks, axis=0)
            self.hi[i:i+len(chunks)] = np.maximum.reduceat(points, chunks, axis=0)

        # 相邻 Morton 叶块再合并一级。只改变包围盒筛选量，不改变精确求交顺序。
        self._groups = None
        if m >= 128:
            step = 16
            indices = np.arange(0, m, step)
            self._groups = (np.minimum.reduceat(self.lo, indices, axis=0)-1.e-9,
                            np.maximum.reduceat(self.hi, indices, axis=0)+1.e-9, np.arange(step))

    def _candidates(self, origin, direction):
        if self._groups is not None:
            low, high, offsets = self._groups
            groups = np.flatnonzero(_intersect(low, high, origin, direction))
            if not len(groups):
                return groups
            if len(groups)*2 < len(low):
                possible = (groups[:, None]*len(offsets)+offsets).ravel()
                possible = possible[possible < len(self.lo)]
                keep = _intersect(self.lo[possible]-1.e-9, self.hi[possible]+1.e-9, origin, direction)
                return possible[keep]
        return np.flatnonzero(_intersect(self.lo-1.e-9, self.hi+1.e-9, origin, direction))

    def pick(self, origin, direction, clip=None):
        selected = self._candidates(origin, direction)
        best = None
        for start in range(0, len(selected), 128):
            indices = (selected[start:start+128, None]*self.stride+np.arange(self.stride)).ravel()
            faces = self.order[indices[indices < len(self.order)]]
            a, b, c = np.moveaxis(self.mesh.vertices[self.mesh.faces[faces]], 1, 0)
            u, v = b-a, c-a
            p = np.cross(direction, v)
            det = (p*u).sum(axis=1)
            ok = abs(det) > np.linalg.norm(u, axis=1)*np.linalg.norm(p, axis=1)*1.e-12
            inv = np.divide(1., det, where=ok, out=np.zeros_like(det))
            offset = origin-a
            q = np.cross(offset, u)
            x, y = (offset*p).sum(axis=1)*inv, (q @ direction)*inv
            t = (q*v).sum(axis=1)*inv
            ok &= (x >= -1.e-8) & (y >= -1.e-8) & (x+y <= 1.+1.e-8) & (t >= 0)
            if clip is not None:
                plane = np.asarray(clip)
                ok &= (origin @ plane[:3]+plane[3]+t*(direction @ plane[:3])) >= -1.e-9
            if not ok.any():
                continue
            i = np.argmin(np.where(ok, t, np.inf))
            if best is None or t[i] < best[0]:
                best = float(t[i]), int(faces[i]), (float(1-x[i]-y[i]), float(x[i]), float(y[i]))
        return best


def section_lines(mesh, plane):
    """三角面与有向平面相交。共面不虚构额外轮廓。"""
    normal = np.asarray(plane[:3])
    if mesh.faces is None or not np.any(normal):
        return np.empty((0, 2, 3))
    values = mesh.vertices @ normal+plane[3]
    result = []
    for start in range(0, len(mesh.faces), 65536):
        f = mesh.faces[start:start+65536]
        d = values[f]
        keep = (d.min(axis=1) < 0.) & (d.max(axis=1) >= 0.)
        if not keep.any():
            continue
        f, d = f[keep], d[keep]
        end = np.roll(d, -1, axis=1)
        i, j = np.where((d < 0) != (end < 0))
        factor = d[i, j]/(d[i, j]-end[i, j])
        a, b = mesh.vertices[f[i, j]], mesh.vertices[f[i, (j+1)%3]]
        part = (a+(b-a)*factor[:, None]).reshape(-1, 2, 3)
        result.append(part[(part[:, 0] != part[:, 1]).any(axis=1)])
    return np.concatenate(result) if result else np.empty((0, 2, 3))


@dataclass(slots=True, eq=False)
class DrawPart:
    mesh: Mesh
    matrix: np.ndarray
    model: np.ndarray
    opacity: float = 1.
    color: str = "medical.volumeHigh"
    style: str = "solid"
    clip: tuple | None = None
    texture: QImage | None = None
    state: str = "ready"
    materials: bool = True

    @property
    def appearance(self):
        if self.materials and self.texture is None and self.state == "ready" and self.style != "points":
            return self.mesh.materials.get("appearance")
        return None

    def project(self, xyz, width, height):
        v = apply(self.matrix, xyz)
        return (v+np.array([1., -1., 0.]))*np.array([width*.5, height*-.5, 1.])

    def hit(self, pos, width, height, index=None, radius=6.):
        mesh = self.mesh
        if self.opacity == 0 or self.state not in ("ready", "updated"):
            return None
        if self.style == "points" or mesh.faces is None or not mesh.faces.size:
            best = None
            for i in range(0, len(mesh.vertices), 65536):
                v = mesh.vertices[i:i+65536]
                coords = self.project(v, width, height)
                d = np.linalg.norm(coords[:, :2]-pos.toTuple(), axis=1)
                valid = d <= radius
                if self.clip is not None:
                    valid &= v @ self.clip[:3]+self.clip[3] >= 0
                if valid.any():
                    k = int(np.argmin(np.where(valid, d, np.inf)))
                    candidate = d[k], coords[k, 2], i+k
                    if best is None or candidate < best:
                        best = candidate
            if best is None:
                return None
            vertex = best[2]
            local, face, weights = mesh.vertices[vertex], None, None
        else:
            inv = np.linalg.inv(self.matrix)
            origin = apply(inv, (2.*pos.x()/width-1., 1.-2.*pos.y()/height, -1.))
            result = (index or FaceIndex(mesh)).pick(origin, inv[:3, 2], self.clip)
            if result is None:
                return None
            _, face, weights = result
            local, vertex = source_point(mesh, face, weights), None
        attributes = {}
        for field, values in (("color", mesh.colors), ("normal", mesh.normals), ("uv", mesh.uv)):
            if values is not None:
                value = values[vertex] if vertex is not None else np.asarray(weights) @ values[mesh.faces[face]]
                attributes[field] = tuple(map(float, value))
        if mesh.source_vertices is not None:
            if vertex is not None:
                attributes["source_vertex"] = int(mesh.source_vertices[vertex])
            else:
                attributes["source_face_vertices"] = tuple(map(int, mesh.source_vertices[mesh.faces[face]]))
        return dict(ref=mesh.ref, partition=mesh.partition, face=face, barycentric=weights, **attributes,
                    vertex=vertex, local=tuple(map(float, local)),
                    world=tuple(map(float, apply(self.model, local))),
                    depth=float(apply(self.matrix, local)[2]))


@dataclass(slots=True, eq=False)
class MeshScene:
    parts: tuple
    region: QRectF
    shape: tuple
    background: str = "medical.mesh"
    multi_mesh = True

    def project(self, key, point):
        part = next((part for part in self.parts if part.mesh.partition == key), None)
        if part is not None:
            return QPointF(*part.project(point, *self.shape)[:2])
        return None
