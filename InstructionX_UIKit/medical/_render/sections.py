# -*- coding: utf-8 -*-
"""同一体、多分区，以世界空间正交基和源仿射为准。"""

from dataclasses import dataclass
from itertools import product
from math import ceil, cos, isfinite, radians, sin

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from .view import ink
from ..documents import Volume
from ..source import MedicalError


_MODES = ("plane", "mip", "minip", "mean", "composite")
_NAMES = ("axial", "coronal", "sagittal")
_MAX_RAYS = 4096
_STRIDE = 12
_ROWS = _STRIDE * 4 + 4 + 128
_RANGE_CHUNK = 1 << 20


def rotation(angles):
    a, b, c = [radians(float(v)) for v in angles]
    if not all(map(isfinite, (a, b, c))):
        raise ValueError("volume.angles")
    return (np.array([[cos(c), -sin(c), 0], [sin(c), cos(c), 0], [0, 0, 1.]]) @
            np.array([[cos(b), 0, sin(b)], [0, 1., 0], [-sin(b), 0, cos(b)]]) @
            np.array([[1, 0, 0], [0, cos(a), -sin(a)], [0, sin(a), cos(a)]]))


def sample_range(data):
    """原始极值及是否全有限。遇缺测值按小块归并，避免整份体数据的临时掩膜与副本。"""
    low, high = data.min(), data.max()
    if data.dtype.kind != "f" or (np.isfinite(low) and np.isfinite(high)):
        return float(low), float(high), True
    low, high = np.inf, -np.inf
    # Volume 持有连续、不可变的数值缓冲。每次只建立一个分块的布尔掩膜。
    flat = data.reshape(-1)
    for start in range(0, flat.size, _RANGE_CHUNK):
        chunk = flat[start:start+_RANGE_CHUNK]
        mask = np.isfinite(chunk)
        low = min(low, float(chunk.min(where=mask, initial=np.inf)))
        high = max(high, float(chunk.max(where=mask, initial=-np.inf)))
    return low, high, False


def sample_window(volume, limits):
    low, high, _ = limits
    if low > high:
        raise MedicalError("volume.empty")
    a, b = sorted(v*volume.slope+volume.intercept for v in (low, high))
    return (a+b)*.5, max(1.e-6, b-a)


class Grid:
    """几何契约要求来源已核验为规则网格，允许倾斜和非方体素。"""

    def __init__(self, volume):
        if (not isinstance(volume, Volume) or not volume.geometry.calibrated or
                volume.voxels.ndim != 3 or volume.dimensions.get("irregular", False) or
                (volume.frame_keys and len(volume.frame_keys) != volume.voxels.shape[0])):
            raise MedicalError("volume.geometry")
        self.volume = volume
        self.bounds = None
        self._sample_range = None
        self._span_cells = None
        geo = volume.geometry
        basis = geo.affine[:3, :3]
        self.shape = np.array(volume.voxels.shape[::-1])
        self.origin = geo.affine[:3, 3]
        self.inverse = np.linalg.inv(basis)
        self.edges = np.asarray(list(product((0., 1.), repeat=3)))*self.shape-.5
        self.corners = geo.to_world(self.edges)
        self.center = geo.to_world((self.shape-1)*.5)
        self.spacing = np.linalg.norm(basis, axis=0)
        self.minimum = np.linalg.svd(basis, compute_uv=False)[-1]
        self.diameter = 2.*np.linalg.norm(self.corners-self.center, axis=1).max()
        if geo.space in ("LPS", "RAS"):
            self.axes = np.eye(3) if geo.space == "LPS" else np.diag([-1., -1., 1.])
        else:
            x = basis[:, 0]/self.spacing[0]
            z = np.cross(x, basis[:, 1])
            z /= np.linalg.norm(z)
            self.axes = np.column_stack((x, np.cross(z, x), z))

    def index(self, world):
        return (np.asarray(world)-self.origin) @ self.inverse.T

    def texture(self, world):
        return (self.index(world)+.5)/self.shape

    def step(self, vector):
        return (self.inverse @ vector)/self.shape

    def axes_for(self, name, angles):
        x, y, z = (self.axes @ rotation(angles)).T
        return {"axial": (x, y, z), "coronal": (x, -z, y), "sagittal": (y, -z, x)}[name]

    def section(self, name, rect, world, *, angles=(0., 0., 0.), thickness=0.,
                mode="plane", zoom=1., pan=(0., 0.)):
        u, v, normal = self.axes_for(name, angles)
        if name not in _NAMES or mode not in _MODES[:4] or not isfinite(thickness) or thickness < 0:
            raise MedicalError("section.mode")
        extent = np.ptp(self.corners @ np.column_stack((u, v)), axis=0)
        w, h = max(1., rect.width()), max(1., rect.height())
        resolution = max(extent[0]/w, extent[1]/h)/zoom
        dot = (world-self.center) @ normal
        center = self.center + normal*dot - resolution*(u*pan[0]+v*pan[1])
        du, dv = u*w*resolution, v*h*resolution
        start = center-(du+dv)*.5
        interval = 1./np.linalg.norm(self.inverse @ normal)
        count = 0 if mode == "plane" or thickness == 0 else ceil(thickness/(2*interval))
        if count*2+1 > _MAX_RAYS:
            raise MedicalError("volume.steps")
        step = normal*(thickness/(count*2)) if count else normal*0.
        return Section(name, rect, start, du, dv, normal, self.texture(start),
                       self.step(du), self.step(dv), self.step(step), count*2+1, mode)

    def limits(self):
        if self._sample_range is None:
            self._sample_range = sample_range(self.volume.voxels)
        return self._sample_range

    def window(self):
        return sample_window(self.volume, self.limits())


@dataclass(eq=False, slots=True)
class Section:
    name: str
    rect: QRectF
    origin: np.ndarray
    u: np.ndarray
    v: np.ndarray
    normal: np.ndarray
    start: np.ndarray
    du: np.ndarray
    dv: np.ndarray
    step: np.ndarray
    count: int
    mode: str

    def world(self, point):
        a = (point.x()-self.rect.left())/self.rect.width()
        b = (point.y()-self.rect.top())/self.rect.height()
        return self.origin + self.u*a + self.v*b

    def screen(self, world):
        d = world-self.origin
        return QPointF(self.rect.x()+self.rect.width()*(d@self.u)/(self.u@self.u),
                       self.rect.y()+self.rect.height()*(d@self.v)/(self.v@self.v))

    def uniforms(self, out, scale):
        r = self.rect
        out[0] = (r.left(), r.top(), r.right(), r.bottom())/scale
        out[1, :3], out[1, 3] = self.start, _MODES.index(self.mode)
        out[2, :3], out[3, :3] = self.du, self.dv
        out[4, :3], out[4, 3] = self.step, self.count

    def render(self, scene, x, y):
        from .sampling import scalar
        coords = self.start+x[..., None]*self.du+y[..., None]*self.dv
        value = None
        for i in range(self.count):
            delta = (i - (self.count-1)*.5)*self.step
            part = scalar(scene.source, coords+delta, scene.linear)
            if self.mode == "mean":
                if value is None:
                    value = np.zeros_like(part)
                    n = np.zeros(part.shape, np.int32)
                n += np.isfinite(part)
                value += np.where(np.isfinite(part), part, 0.)
            elif value is None:
                value = part
            else:
                value = (np.fmax if self.mode == "mip" else np.fmin)(value, part)
        if self.mode == "mean":
            value = np.where(n, value/np.maximum(n, 1), np.nan)
        grey = np.clip((value-scene.center)/scene.width+.5, 0., 1.)
        return 1.-grey if scene.invert else grey


@dataclass(eq=False, slots=True)
class VolumeScene:
    source: Volume
    parts: tuple
    shape: tuple
    center: float
    width: float
    linear: bool = True
    invert: bool = False
    background: str = "medical.image"
    grid: Grid | None = None
    color = False
    shader = "sections"
    uniform_size = _ROWS*16

    @property
    def samples(self):
        return self.source.voxels

    def finite_samples(self):
        if self.grid is not None and self.grid.volume is self.source:
            return self.grid.limits()[2]
        return bool(np.isfinite(self.samples).all())

    def block_values(self):
        """密集体继续走原始管线。启发式只选择等价算法，不参与射线实际跳过判定。"""
        ray = next((p for p in self.parts if p.name == "spaceView"), None)
        if ray is None or ray.grid.bounds is None:
            return None
        bounds = ray.grid.bounds
        if ray.mode == "composite":
            if ray.transparent < 0.:
                return None
            high = (self.source.slope > 0.) != self.invert
            # 取有界均匀子集估计稀疏度。着色器始终读取每个经过的块的完整界限。
            candidates = bounds.reshape(-1, 2)[:, int(high)]
            candidates = candidates[::1+(len(candidates)-1)//8192]
            threshold = self.center+(ray.transparent-.5)*self.width*(-1. if self.invert else 1.)
            cutoff = (threshold-self.source.intercept)/self.source.slope
            sparse = candidates < cutoff if high else candidates > cutoff
            if np.count_nonzero(sparse) < candidates.size*.25:
                return None
        return bounds

    def uniforms(self, d, encoding, *, blocks=False, spans=False):
        a = np.zeros((_ROWS, 4), dtype=np.float32)
        a[0] = (1. if d.isYUpInNDC() else -1., 32768. if self.samples.dtype.kind == "i" else 0.,
                self.source.slope, self.source.intercept)
        a[1] = self.center, self.width, self.invert, self.linear
        a[2] = ink(self.background).getRgbF()
        a[3] = len(self.parts), encoding, 0, 0
        if blocks:
            from .block_index import edge_for
            a[3, 2] = edge_for(self.samples)
        scale = np.array(self.shape*2, float)
        for i, part in enumerate(self.parts):
            part.uniforms(a[4+i*_STRIDE:4+(i+1)*_STRIDE], scale)
            if hasattr(part, "nodes"):
                if spans:
                    a[3, 3] = part.focal
                a[4+i*_STRIDE+8:4+i*_STRIDE+11, 3] = part.grid.shape
                nodes = a[-128:].reshape(64, 2, 4)[:len(part.nodes)]
                nodes[:, 0, 0] = part.nodes[:, 0]
                nodes[:, 1] = part.nodes[:, 1:]
        return a.tobytes()
