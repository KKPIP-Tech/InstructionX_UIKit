# -*- coding: utf-8 -*-
"""曲面和相邻横断面共用一份三维体，软件参照与 QRhi 使用同一几何。"""

from dataclasses import dataclass
from math import ceil, isfinite

import numpy as np

from .sections import Section, _MODES, _MAX_RAYS
from .view import ink
from ..arch import ArchPath
from ..source import MedicalError


_ROWS = 9+17*5+2*256


def plane(name, grid, rect, center, u, v):
    normal = np.cross(u, v)
    normal /= np.linalg.norm(normal)
    origin = center-(u+v)*.5
    return Section(name, rect, origin, u, v, normal, grid.texture(origin),
                   grid.step(u), grid.step(v), np.zeros(3), 1, "plane")


def axial(grid, rect, path):
    """在路径平面内优先保持原空间的左右方向，斜面也不强制改成轴位。"""
    normal = path.up
    x, y, z = grid.axes.T
    a = x - normal*(x@normal)
    if np.linalg.norm(a) < 1.e-6:
        a = y - normal*(y@normal)
    a /= np.linalg.norm(a)
    b = np.cross(normal, a)
    if b@y < -1.e-8:
        b = -b
    center = grid.center+normal*((path.points[0]-grid.center)@normal)
    width, height = np.ptp(grid.corners @ np.column_stack((a, b)), axis=0)
    scale = max(width/rect.width(), height/rect.height())
    return plane("path", grid, rect, center, a*scale*rect.width(), b*scale*rect.height())


@dataclass(eq=False, slots=True)
class Strip:
    rect: object
    grid: object
    path: ArchPath
    height: float
    mode: str
    count: int
    step: float
    name = "strip"

    def render(self, scene, x, y):
        from .sampling import scalar
        p, normals = self.path.sample(x*self.path.length)
        origin = self.grid.texture(p)
        pos = origin+(.5-y[..., None])*self.grid.step(self.path.up*self.height)
        step = (normals @ self.grid.inverse.T)/self.grid.shape*self.step
        values, n = None, None
        for i in range(self.count):
            part = scalar(scene.source, pos + (i-(self.count-1)*.5)*step, scene.linear)
            if self.mode == "mean":
                if values is None:
                    values = np.zeros_like(part)
                    n = np.zeros(part.shape, np.int32)
                n += np.isfinite(part)
                values += np.where(np.isfinite(part), part, 0.)
            elif values is None:
                values = part
            else:
                values = (np.fmax if self.mode == "mip" else np.fmin)(values, part)
        if n is not None:
            values = np.where(n, values/np.maximum(n, 1), np.nan)
        grey = np.clip((values-scene.center)/scene.width+.5, 0., 1.)
        return 1.-grey if scene.invert else grey


def slab(grid, thickness, mode):
    if (mode not in _MODES[:4] or not isfinite(thickness) or thickness < 0 or
            (mode == "plane" and thickness != 0.)):
        raise MedicalError("section.mode")
    half = thickness/(2*grid.minimum)
    if half > (_MAX_RAYS-1)//2:
        raise MedicalError("volume.steps")
    n = ceil(half)
    return n*2+1, thickness/(n*2) if n else 0.


@dataclass(eq=False, slots=True)
class CurvedScene:
    source: object
    parts: tuple
    shape: tuple
    center: float
    width: float
    linear: bool
    invert: bool
    background = "medical.image"
    color = False
    shader = "curved"
    uniform_size = _ROWS*16

    @property
    def samples(self):
        return self.source.voxels

    def uniforms(self, d, encoding):
        a = np.zeros((_ROWS, 4), np.float32)
        a[0] = (1. if d.isYUpInNDC() else -1., 32768. if self.samples.dtype.kind == "i" else 0.,
                self.source.slope, self.source.intercept)
        a[1] = self.center, self.width, self.invert, self.linear
        a[2] = ink(self.background).getRgbF()
        strip, *planes = self.parts
        grid, path, r = strip.grid, strip.path, strip.rect
        n = len(path.points)
        a[3] = len(planes), encoding, n, strip.count
        scale = np.array(self.shape*2, float)
        a[4] = (r.left(), r.top(), r.right(), r.bottom())/scale
        a[5, :3], a[5, 3] = grid.step(-path.up*strip.height), _MODES.index(strip.mode)
        a[6:9, :3] = grid.inverse.T/grid.shape*strip.step
        for i, part in enumerate(planes):
            part.uniforms(a[9+5*i:14+5*i], scale)
        a[94:94+n, :3] = grid.texture(path.points)
        a[94:94+n, 3] = path.distances/path.length
        a[350:350+n, :3] = path.normals
        return a.tobytes()
