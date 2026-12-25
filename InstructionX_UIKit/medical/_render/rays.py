# -*- coding: utf-8 -*-
"""相机与真实体素空间的射线盒相交、定步采样及独立拾取基准。"""

from itertools import product
from math import isfinite, radians, tan

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor

from ..source import MedicalError
from .sampling import scalar
from .sections import rotation, _MAX_RAYS
from .view import ink


def default_curve():
    return tuple((position, ink(role).name(), opacity)
                 for position, role, opacity in ((0., "medical.volumeLow", 0.),
                                                  (.22, "medical.volumeLow", 0.),
                                                  (.34, "medical.volumeMid", .075),
                                                  (.62, "medical.volumeMid", .32),
                                                  (1., "medical.volumeHigh", .82)))


def curve_points(points):
    """输入为灰阶归一化位置、颜色、非预乘透明度。"""
    pairs = []
    for x, color, alpha in points:
        if len(pairs) >= 32 or not 0 <= x <= 1 or (pairs and x <= pairs[-1][0]) or not 0 <= alpha <= 1:
            raise MedicalError("volume.transfer")
        c = QColor(color)
        if not c.isValid():
            raise MedicalError("volume.color")
        pairs.append((float(x), c.name(), float(alpha)))
    if len(pairs) < 2 or pairs[0][0] != 0. or pairs[-1][0] != 1.:
        raise MedicalError("volume.transfer")
    return tuple(pairs)


def validate_crop(crop):
    limits = np.asarray(crop, float)
    if (limits.shape != (3, 2) or not np.isfinite(limits).all() or
            (limits[:, 0] >= limits[:, 1]).any() or (limits < 0.).any() or (limits > 1.).any()):
        raise MedicalError("volume.crop")
    return tuple(tuple(map(float, p)) for p in limits)


class RayBox:
    """用一条基础射线和两条差分向量描述相机。物理方向单位为每世界长度。"""

    name = "spaceView"

    def __init__(self, grid, rect, *, angles=(-18., 24., -12.), zoom=1., perspective=False, fov=35.,
                 crop=((0., 1.),)*3, opacity=.84, mode="composite", step=None, curve=None,
                 interpolation="linear", shade=True, focus=None):
        self.grid, self.rect = grid, rect
        self.lo, self.hi = np.asarray(validate_crop(crop)).T
        self.opacity = float(opacity)
        self.mode = mode
        self.shade = shade
        self.perspective = perspective
        if (mode not in ("composite", "mip", "minip") or not 0 <= opacity <= 1
                or interpolation not in ("linear", "step", "smooth") or
                not 5 <= fov <= 120 or not .05 <= zoom <= 64):
            raise MedicalError("volume.camera")
        self.interpolation = ("linear", "step", "smooth").index(interpolation)
        self.step = float(grid.minimum*.55 if step is None else step)
        if (not isfinite(self.step) or self.step <= 0 or grid.diameter/self.step > _MAX_RAYS):
            raise MedicalError("volume.steps")
        self.curve = curve_points(default_curve() if curve is None else curve)
        self.nodes = np.array([(x, *QColor(c).getRgbF()[:3], a) for x, c, a in self.curve])
        self.center = grid.center if focus is None else np.asarray(focus, float)
        self.right, self.down, self.aim = (grid.axes @ rotation(angles) @
                                         np.array([[1., 0., 0.], [0., 0., 1.], [0., -1., 0.]])).T
        w, h = max(1, rect.width()), max(1, rect.height())
        self.width = grid.diameter*.92*max(w/h, 1.)/zoom
        self.height = grid.diameter*.92*max(h/w, 1.)/zoom
        self.focal = grid.diameter*1.5 if perspective else grid.diameter
        if perspective:
            factor = tan(radians(fov*.5))/tan(radians(17.5))
            self.width *= factor
            self.height *= factor
        self.eye = self.center-self.aim*self.focal
        self.origin = grid.texture(self.eye)
        self.u = grid.step(self.right)*self.width
        self.v = grid.step(self.down)*self.height
        self.direction = grid.step(self.aim)
        self._metric = grid.volume.geometry.affine[:3, :3]*grid.shape
        self._axis = np.stack([grid.step(v)*grid.minimum for v in (self.right, self.down, self.aim)])

    def project(self, world):
        vector = np.asarray(world)-self.center
        depth = self.focal+vector @ self.aim
        factor = self.focal/max(depth, 1.e-9) if self.perspective else 1.
        return self.rect.center()+QPointF(float(vector @ self.right)*self.rect.width()*factor/self.width,
                                          float(vector @ self.down)*self.rect.height()*factor/self.height)

    def corners(self):
        indices = np.asarray(list(product(*zip(self.lo, self.hi))))*self.grid.shape-.5
        return [self.project(point) for point in self.grid.volume.geometry.to_world(indices)]

    def directions(self):
        return tuple((a @ self.right, a @ self.down) for a in self.grid.axes.T)

    def uniforms(self, out, scale):
        r = self.rect
        out[0] = (r.left(), r.top(), r.right(), r.bottom())/scale
        out[1, :3], out[1, 3] = self.origin, 4.
        out[2, :3], out[2, 3] = self.u, self.width
        out[3, :3], out[3, 3] = self.v, self.height
        out[4, :3], out[4, 3] = self.direction, self.focal if self.perspective else 0.
        out[5, :3], out[5, 3] = self.lo, self.step
        out[6, :3], out[6, 3] = self.hi, ("composite", "mip", "minip").index(self.mode)
        out[7] = self.opacity, self.interpolation, self.shade, self.grid.minimum
        out[8:11, :3] = self._axis
        out[11, 0] = len(self.nodes)

    def _range(self, x, y):
        off = (x[..., None]-.5)*self.u+(y[..., None]-.5)*self.v
        if self.perspective:
            origin = self.origin
            direction = self.direction+off/self.focal
            direction /= np.linalg.norm(direction @ self._metric.T, axis=-1)[..., None]
        else:
            origin = self.origin+off
            direction = self.direction
        inv = 1./np.where(abs(direction) < 1.e-12, 1.e-12, direction)
        a, b = (self.lo-origin)*inv, (self.hi-origin)*inv
        start = np.maximum(0., np.minimum(a, b).max(axis=-1))
        end = np.maximum(a, b).min(axis=-1)
        count = np.ceil(np.maximum(end-start, 0.)/self.step).astype(int)
        return origin, direction, start, end, count

    def _color(self, grey):
        nodes = self.nodes
        i = np.clip(np.searchsorted(nodes[:, 0], grey, side="right"), 1, len(nodes)-1)
        left, right = nodes[i-1], nodes[i]
        t = np.clip((grey-left[..., 0])/(right[..., 0]-left[..., 0]), 0., 1.)
        if self.interpolation == 1:
            t = np.floor(t)
        elif self.interpolation == 2:
            t = t*t*(3-2*t)
        return left[..., 1:]+t[..., None]*(right[..., 1:]-left[..., 1:])

    def _light(self, point, linear):
        gradient = []
        for d in self._axis:
            a, b = (scalar(self.grid.volume, np.clip(point+s*d, 0., 1.), linear) for s in (1, -1))
            gradient.append(np.nan_to_num(a-b))
        vec = np.stack(gradient, axis=-1)
        size = np.linalg.norm(vec, axis=-1)
        dot = np.abs(vec @ np.array([-.34, -.47, -.81]))/np.maximum(size, 1.e-12)
        return np.where(size > 1.e-5, .42+.68*dot, .93)

    def render(self, scene, x, y, *, pick=False):
        origin, direction, start, end, count = self._range(x, y)
        color = np.zeros((*count.shape, 3))
        accumulated = np.zeros(count.shape)
        best = np.full(count.shape, np.nan)
        depth = np.full(count.shape, np.nan)
        for i in range(int(count.max(initial=0))):
            active = (i < count) & (accumulated < .995)
            if not np.any(active):
                break
            travel = start+i*self.step
            length = np.maximum(0., np.minimum(self.step, end-travel))
            dist = travel+.5*length
            pos = origin+direction*dist[..., None]
            value = scalar(scene.source, pos, scene.linear)
            active &= np.isfinite(value)
            if self.mode != "composite":
                better = np.isnan(best) | ((value > best) if self.mode == "mip" else (value < best))
                depth = np.where(active & better, dist, depth)
                best = np.where(active & better, value, best)
                continue
            g = np.clip((np.nan_to_num(value)-scene.center)/scene.width+.5, 0, 1)
            rgba = self._color(1.-g if scene.invert else g)
            weight = np.where(active, (1.-accumulated)*(1.-np.power(
                1.-rgba[..., 3]*self.opacity, length/self.grid.minimum)), 0.)
            color += rgba[..., :3]*weight[..., None]
            accumulated += weight
            depth = np.where(np.isnan(depth) & (accumulated >= .1), dist, depth)
        if pick:
            if not np.isfinite(depth).all():
                return None
            return origin+direction*depth[..., None]
        if self.mode != "composite":
            g = np.clip((best-scene.center)/scene.width+.5, 0, 1)
            return 1.-g if scene.invert else g
        if self.shade:
            pos = origin+direction*np.nan_to_num(depth)[..., None]
            factor = np.where(np.isfinite(depth), self._light(pos, scene.linear), 1.)
            color *= factor[..., None]
        return color + (1.-accumulated[..., None])*ink(scene.background).getRgbF()[:3]

    def pick(self, scene, pos):
        if not self.rect.contains(pos):
            return None
        x = np.asarray((pos.x()-self.rect.x())/self.rect.width())
        y = np.asarray((pos.y()-self.rect.y())/self.rect.height())
        coords = self.render(scene, x, y, pick=True)
        if coords is None:
            return None
        index = coords*self.grid.shape-.5
        return dict(ref=scene.source.ref, index=tuple(index), world=tuple(scene.source.geometry.to_world(index)),
                    value=float(scalar(scene.source, coords, scene.linear)), unit=scene.source.unit,
                    mode=self.mode, step=self.step)
