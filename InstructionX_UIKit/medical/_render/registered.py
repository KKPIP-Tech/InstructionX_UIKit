# -*- coding: utf-8 -*-
"""同一套源索引到附着层纹理的投影。像素与体素都以中心为零基原点。"""

from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QRectF

from ..documents import FrameRef
from .layers import Plane
from .pixels import as_image


def size(obj):
    if isinstance(obj, FrameRef):
        return np.array((*obj.pixels.shape[:2][::-1], 1))
    return np.array(obj.voxels.shape[::-1])


def texture_matrix(source, target, matrix):
    """由两网格间的索引映射得到纹理外边界间的映射。"""
    start, end = size(source), size(target)
    a = np.eye(4)
    a[:3, :3] = matrix[:3, :3] * start / end[:, None]
    a[:3, 3] = (matrix[:3, 3]-.5*matrix[:3, :3].sum(axis=1)+.5)/end
    return a


@dataclass(frozen=True, slots=True)
class MappedPlane:
    name: str
    rect: QRectF
    start: np.ndarray
    du: np.ndarray
    dv: np.ndarray

    def coord(self, x, y):
        return self.start+x[..., None]*self.du+y[..., None]*self.dv

    def uniforms(self, out, shape):
        r = self.rect
        out[0] = (r.left(), r.top(), r.right(), r.bottom())/np.array(shape*2, float)
        out[1, :3] = self.start
        out[2, :3] = self.du
        out[3, :3] = self.dv


def planes(view, base, matrix, target):
    texture = texture_matrix(base.source, target, matrix)
    a, d = texture[:3, :3], texture[:3, 3]
    if isinstance(base, Plane):
        rect = view.image_rect()
        dx, dy = a@base.dx, a@base.dy
        origin = a@base.origin + d + dx*(rect.x()/view.width()) + dy*(rect.y()/view.height())
        return (MappedPlane("image", rect, origin, dx*(rect.width()/view.width()),
                            dy*(rect.height()/view.height())),)
    return tuple(MappedPlane(p.name, p.rect, a@p.start+d, a@p.du, a@p.dv)
                 for p in base.parts if hasattr(p, "start") and p.mode == "plane")


def paint_tiles(painter, mapped, dpr, render):
    """软件参考分条重建源采样，每次最多约六万像素。"""
    r = mapped.rect
    w, h = max(1, round(r.width()*dpr)), max(1, round(r.height()*dpr))
    step = max(1, 65536//w)
    x = (np.arange(w)[None, :]+.5)/w
    for j in range(0, h, step):
        end = min(h, j+step)
        y = (np.arange(j, end)[:, None]+.5)/h
        rgba = render(mapped, x, y)
        strip = QRectF(r.x(), r.y()+r.height()*j/h, r.width(), r.height()*(end-j)/h)
        painter.drawImage(strip, as_image(np.rint(255*np.clip(rgba, 0., 1.)).astype(np.uint8)))
