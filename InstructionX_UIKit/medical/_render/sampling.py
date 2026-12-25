# -*- coding: utf-8 -*-
"""体数据软件基准。分片计算最终像素，保持输入域和输出分辨率。"""

import numpy as np
from PySide6.QtCore import QRectF

from .pixels import as_image
from .view import ink


def scalar(volume, coords, linear=True):
    data = volume.voxels
    shape = np.asarray(data.shape[::-1])
    inside = ((coords >= 0.) & (coords <= 1.)).all(axis=-1)
    src = np.clip(coords*shape-(.5 if linear else 0.), 0, shape-1)
    ix = np.floor(src).astype(np.intp)
    x, y, z = np.moveaxis(ix, -1, 0)
    if linear:
        fx, fy, fz = np.moveaxis(src-ix, -1, 0)
        u, v, w = (np.minimum(val+1, n-1) for val, n in zip((x, y, z), shape))
        def blend(a, b, factor):
            return np.where(factor == 0, a, a*(1.-factor)+b*factor)
        def bilinear(k):
            return blend(blend(data[k, y, x], data[k, y, u], fx),
                         blend(data[k, v, x], data[k, v, u], fx), fy)
        raw = blend(bilinear(z), bilinear(w), fz)
    else:
        raw = data[z, y, x].astype(float)
    return np.where(inside & np.isfinite(raw), raw*volume.slope+volume.intercept, np.nan)


def draw_scene(p, scene, dpr):
    for section in scene.parts:
        rect = section.rect
        width, height = max(1, round(rect.width()*dpr)), max(1, round(rect.height()*dpr))
        x = (np.arange(width)[None, :]+.5)/width
        pixels = np.zeros((height, width, 4), np.uint8)
        stride = max(1, 65536//width)
        for top in range(0, height, stride):
            y = (np.arange(top, min(top+stride, height))[:, None]+.5)/height
            values = section.render(scene, x, y)
            if values.ndim == 2:
                values = np.repeat(values[..., None], 3, axis=2)
            rows = pixels[top:top+stride]
            rows[..., :3] = np.rint(np.clip(np.nan_to_num(values)*255, 0, 255)).astype(np.uint8)
            rows[..., 3] = np.where(np.isfinite(values).all(axis=2), 255, 0)
        p.fillRect(QRectF(rect), ink(scene.background))
        p.drawImage(rect, as_image(pixels))
