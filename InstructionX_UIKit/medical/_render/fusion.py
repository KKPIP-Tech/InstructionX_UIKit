# -*- coding: utf-8 -*-
"""二维或三维第二序列的同窗采样。查找与混合时不写回源值。"""

from dataclasses import dataclass

import numpy as np
from PySide6.QtGui import QColor

from .layers import Plane

MODES = ("blend", "tint", "checker", "lens")


@dataclass(frozen=True, slots=True)
class FusionPass:
    image: Plane
    shape: tuple
    planes: tuple
    mode: str
    opacity: float
    tint: str
    lens: tuple
    radius: float
    cell: float

    as_volume = True
    composite = True
    shader = "fusion"
    uniform_size = 21*16

    @property
    def source(self):
        return self.image.source

    @property
    def samples(self):
        return self.image.samples

    @property
    def color(self):
        return self.image.color

    @property
    def linear(self):
        return self.image.linear

    def uniforms(self, d, encoding):
        a = np.zeros((21, 4), np.float32)
        a[0] = (1. if d.isYUpInNDC() else -1., 32768. if self.samples.dtype.kind == "i" else 0.,
                self.source.slope, self.source.intercept)
        a[1] = self.image.center, self.image.width, self.image.invert, self.linear
        a[2] = len(self.planes), encoding, MODES.index(self.mode), self.opacity
        a[3] = *self.lens, self.radius, self.cell
        a[4] = *QColor(self.tint).getRgbF()[:3], 0.
        for i, plane in enumerate(self.planes):
            plane.uniforms(a[5+4*i:9+4*i], self.shape)
            a[6+4*i, 3] = plane.rect.width()
            a[7+4*i, 3] = plane.rect.height()
        return a.tobytes()

    def sample(self, plane, x, y):
        c = plane.coord(x, y)
        if self.color:
            h, w = self.samples.shape[:2]
            xy = np.clip(c[..., :2]*(w, h)-(.5 if self.linear else 0.), 0, (w-1, h-1))
            ix, iy = np.moveaxis(np.floor(xy).astype(int), -1, 0)
            valid = np.all((c >= 0) & (c <= 1), axis=-1)
            result = np.zeros((*ix.shape, 4))
            for dy in range(1+int(self.linear)):
                for dx in range(1+int(self.linear)):
                    xx, yy = np.minimum(ix+dx, w-1), np.minimum(iy+dy, h-1)
                    samples = self.samples[yy, xx]/255.
                    alpha = samples[..., 3] if samples.shape[-1] == 4 else 1.
                    mask = getattr(self.source, "valid", None)
                    if mask is not None:
                        alpha = alpha*mask[yy, xx]
                    weight = 1.
                    if self.linear:
                        fx, fy = xy[..., 0]-ix, xy[..., 1]-iy
                        weight = (fx if dx else 1.-fx)*(fy if dy else 1.-fy)
                    result[..., :3] += samples[..., :3]*np.asarray(weight)[..., None]
                    result[..., 3] += alpha*weight
            if self.image.invert:
                result[..., :3] = 1.-result[..., :3]
            result[..., 3] *= valid
        else:
            layer = Plane(self.source, self.image.center, self.image.width, self.image.invert,
                          self.linear, plane.start, plane.du, plane.dv)
            grey = layer.display(x, y)
            result = np.empty((*grey.shape, 4))
            result[..., :3] = np.nan_to_num(grey)[..., None]
            result[..., 3] = np.isfinite(grey)
        w, h = plane.rect.width(), plane.rect.height()
        if self.mode == "tint":
            result[..., :3] *= QColor(self.tint).getRgbF()[:3]
        elif self.mode == "checker":
            result[..., 3] *= (np.floor(x*w/self.cell)+np.floor(y*h/self.cell)) % 2 == 0
        elif self.mode == "lens":
            distance = np.hypot((x-self.lens[0])*w, (y-self.lens[1])*h)
            result[..., 3] *= distance <= self.radius
        result[..., 3] *= self.opacity
        return result
