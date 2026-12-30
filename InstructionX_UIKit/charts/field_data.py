# -*- coding: utf-8 -*-
"""规则场的空间标定、有效域与数值采样。行对应 y，列对应 x。"""

from dataclasses import dataclass
from math import isfinite

import numpy as np


def finite_array(values, label, ndim=None, *, allow_missing=False):
    a = np.asarray(values)
    if a.dtype.kind not in "iuf" or (ndim is not None and a.ndim != ndim):
        raise ValueError(f"{label} 数值类型或形状不符")
    if not allow_missing and not np.isfinite(a).all():
        raise ValueError(f"{label} 必须全部有限")
    return a


def ordered(values, label, *, descending=False):
    a = finite_array(values, label, 1).astype(np.float64, copy=False)
    d = np.diff(a)
    if not (np.all(d > 0) or descending and np.all(d < 0)):
        raise ValueError(f"{label} 必须严格单调")
    return a


def _axis(data, key, n, i, center):
    supplied = data.get(key)
    if supplied is None:
        origin = data.get("origin", (0., 0.))
        spacing = data.get("spacing", (1., 1.))
        if len(origin) != 2 or len(spacing) != 2:
            raise ValueError("origin 和 spacing 必须各有两列")
        supplied = float(origin[i]) + (np.arange(n) + (.5 if center else 0)) * float(spacing[i])
    axis = ordered(supplied, key, descending=True)
    if len(axis) != n:
        raise ValueError(f"{key} 长度与数值矩阵不匹配")
    return axis


def _cell_edges(a):
    edges = np.empty(a.size + 1)
    edges[1:-1] = (a[:-1] + a[1:]) / 2
    edges[0] = a[0] - (a[1] - a[0]) / 2
    edges[-1] = a[-1] + (a[-1] - a[-2]) / 2
    return edges


def _orientation(data):
    basis = finite_array(data.get("direction", np.eye(2)), "direction", 2)
    if basis.shape != (2, 2) or not np.allclose(basis.T @ basis, np.eye(2), atol=1e-6):
        raise ValueError("direction 需要二维正交基")
    return basis.astype(np.float64, copy=False)


def _components(data, count):
    key = data.get("values")
    if key is None:
        if count == 1:
            key = data.get("Z")
        elif count == 2 and "U" in data and "V" in data:
            key = np.stack((data["U"], data["V"]), axis=-1)
        elif count == 3 and all(k in data for k in ("Txx", "Txy", "Tyy")):
            key = np.stack((data["Txx"], data["Txy"], data["Tyy"]), axis=-1)
    if key is None:
        raise ValueError("data 缺少 values")
    a = finite_array(key, "values", 2 if count == 1 else 3, allow_missing=True)
    if count != 1 and a.shape[-1] != count:
        raise ValueError(f"values 末维需要 {count} 个分量")
    if min(a.shape[:2]) < 2:
        raise ValueError("规则场每个方向至少需要两个样点")
    return a


@dataclass(frozen=True, slots=True)
class Field:
    x: np.ndarray
    y: np.ndarray
    values: np.ndarray
    valid: np.ndarray
    center: bool
    reversed_x: bool
    reversed_y: bool
    direction: np.ndarray
    origin: np.ndarray
    unit: str

    @classmethod
    def read(cls, data, count=1):
        if not isinstance(data, dict):
            data = {"values": data}
        a = _components(data, count)
        ny, nx = a.shape[:2]
        location = data.get("location", "node")
        if location not in ("node", "cell", "center"):
            raise ValueError("location 需要 node 或 cell")
        center = location != "node"
        x, y = _axis(data, "x", nx, 0, center), _axis(data, "y", ny, 1, center)
        valid = np.isfinite(a if count == 1 else a[...,0])
        for component in range(1,count):
            valid &= np.isfinite(a[...,component])
        if data.get("missing") is not None:
            miss = a == data["missing"]
            valid &= ~(miss if count == 1 else miss.any(axis=-1))
        for field in ("valid", "mask"):
            if field not in data:
                continue
            bits = np.asarray(data[field])
            if bits.shape != (ny, nx) or bits.dtype.kind not in "bui":
                raise ValueError(f"{field} 需要与网格同形的布尔矩阵")
            valid &= bits.astype(bool) if field == "valid" else ~bits.astype(bool)
        rx, ry = bool(x[0] > x[-1]), bool(y[0] > y[-1])
        if rx:
            x, a, valid = x[::-1], a[:, ::-1], valid[:, ::-1]
        if ry:
            y, a, valid = y[::-1], a[::-1], valid[::-1]
        origin = finite_array(data.get("origin", (0., 0.)), "origin", 1)
        if origin.shape != (2,):
            raise ValueError("origin 需要两个坐标")
        return cls(x, y, a, valid, center, rx, ry, _orientation(data), origin, str(data.get("unit", "")))

    def local_bounds(self):
        x, y = (_cell_edges(self.x), _cell_edges(self.y)) if self.center else (self.x, self.y)
        return x[0], y[0], x[-1], y[-1]

    def bounds(self):
        a, b, c, d = self.local_bounds()
        x, y = self.world(np.array([a, a, c, c]), np.array([b, d, b, d]))
        return [[float(x.min()), float(y.min())], [float(x.max()), float(y.max())]]

    def world(self, x, y):
        return self._map(x, y, self.direction)

    def _map(self, x, y, m):
        ox, oy = self.origin
        x, y = x - ox, y - oy
        return m[0, 0] * x + m[0, 1] * y + ox, m[1, 0] * x + m[1, 1] * y + oy

    def source(self, i, j):
        return (len(self.x) - 1 - i if self.reversed_x else i,
                len(self.y) - 1 - j if self.reversed_y else j)

    def sample(self, x, y, method="bilinear", *, renormalize=False):
        """数据域采样。无效点只通过 valid 解释，不能把返回的空值当成零。"""
        x, y = self._map(np.asarray(x), np.asarray(y), self.direction.T)
        x, y = np.broadcast_arrays(x, y)
        a, b, c, d = self.local_bounds()
        inside = (x >= a) & (x <= c) & (y >= b) & (y <= d)
        i = (np.searchsorted(self.x, x, side="right") - 1).clip(0, len(self.x) - 2)
        j = (np.searchsorted(self.y, y, side="right") - 1).clip(0, len(self.y) - 2)
        u = ((x - self.x[i]) / (self.x[i + 1] - self.x[i])).clip(0, 1)
        v = ((y - self.y[j]) / (self.y[j + 1] - self.y[j])).clip(0, 1)
        ix, iy = i + (u >= .5), j + (v >= .5)
        if method == "nearest":
            return self.values[iy, ix], self.valid[iy, ix] & inside, self.source(ix, iy)
        if method != "bilinear":
            raise ValueError("插值方式需要 nearest 或 bilinear")
        vector = self.values.ndim == 3
        result = np.zeros(x.shape + self.values.shape[2:], dtype=float)
        mass = np.zeros(x.shape)
        for dx, dy, weight in ((0, 0, (1-u)*(1-v)), (1, 0, u*(1-v)),
                               (1, 1, u*v), (0, 1, (1-u)*v)):
            ok = self.valid[j + dy, i + dx]
            w = np.where(ok, weight, 0)
            mass += w
            src = self.values[j + dy, i + dx]
            if vector:
                w, ok = w[..., None], ok[..., None]
            result += np.where(ok, src, 0) * w
        if renormalize:
            denom = np.where(mass > 0, mass, 1)
            result /= denom[..., None] if vector else denom
        valid = (mass > 0 if renormalize else mass >= 1 - 1.e-12) & inside
        return result, valid, self.source(ix, iy)

    def probe(self, x, y, method="bilinear", *, renormalize=False):
        if not isfinite(x) or not isfinite(y):
            return None
        z, valid, (i, j) = self.sample(x, y, method, renormalize=renormalize)
        if not valid:
            return None
        return dict(value=np.asarray(z).tolist(), column=int(i), row=int(j), x=x, y=y,
                    dataIndex=int(j * len(self.x) + i), unit=self.unit,
                    interpolation=method, renormalized=renormalize)

    def section(self, path, step, method="bilinear"):
        """保留转角，按真实物理距离采样，每处共享端点只记录一次。"""
        line = finite_array(path, "path", 2)
        if len(line) < 2 or line.shape[1] != 2 or not isfinite(step) or step <= 0:
            raise ValueError("剖线需要至少两个坐标和正步长")
        points, distance, passed = [line[:1]], [np.asarray([0.])], 0.
        for start, end in zip(line, line[1:]):
            length = np.linalg.norm(end - start)
            count = int(np.ceil(length / step))
            if count:
                f = np.arange(1, count + 1) / count
                points.append(start + (end - start) * f[:, None])
                distance.append(passed + length * f)
                passed += length
        points = np.vstack(points)
        values, valid, _ = self.sample(points[:, 0], points[:, 1], method)
        return np.concatenate(distance), points, np.where(valid, values, np.nan)
