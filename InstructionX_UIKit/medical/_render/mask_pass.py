# -*- coding: utf-8 -*-
"""标签和分数纹理的平面、斜切与三维投影，只按精确码值选择颜色。"""

from dataclasses import dataclass

import numpy as np
from PySide6.QtGui import QColor

from .registered import planes, texture_matrix

STYLES = ("fill", "outline", "both")
MAX_LABELS = 128
_REGION = 12
_FIRST = 6+_REGION*4


@dataclass(eq=False, slots=True)
class MaskPass:
    source: object
    shape: tuple
    transform: np.ndarray
    parts: tuple
    colors: tuple
    style: str
    opacity: float
    edge: float

    shader = "mask"
    as_volume = composite = discrete = True
    color = linear = False
    uniform_size = (_FIRST+MAX_LABELS)*16

    @property
    def samples(self):
        return self.source._data

    def changed_regions(self, revision):
        """各设备单独消费脏区修订。越过历史窗口后从当前副本全量恢复。"""
        data = self.samples
        queue = self.source._dirty
        if revision == self.source.revision:
            return
        if revision is None or not queue or revision < queue[0][0]-1:
            for z, plane in enumerate(data):
                yield z, 0, 0, plane
            return
        dirty = {}
        for number, ((x, u), (y, v), (lo, hi)) in queue:
            if number <= revision:
                continue
            for z in range(lo, hi):
                a, b, c, d = dirty.get(z, (x, y, u, v))
                dirty[z] = min(x, a), min(y, b), max(u, c), max(v, d)
        for z, (a, b, c, d) in dirty.items():
            yield z, a, b, data[z, b:d, a:c]

    def uniforms(self, device, encoding):
        mask = self.source.mask
        a = np.zeros((_FIRST+MAX_LABELS, 4), np.float32)
        a[0] = 1. if device.isYUpInNDC() else -1., len(self.parts), len(self.colors), self.opacity
        a[1] = (255 if encoding == 5 else 65535, STYLES.index(self.style),
                mask.maximum if mask.kind != "label" else 0., self.edge)
        a[2] = self.shape[0], self.shape[1], 0., 0.
        a[3:6] = self.transform[:3]
        for i, part in enumerate(self.parts):
            start = 6+i*_REGION
            if part.name == "spaceView":
                part.uniforms(a[start:start+_REGION], np.array(self.shape*2, float))
            else:
                part.uniforms(a[start:start+_REGION], self.shape)
        for i, (number, color) in enumerate(self.colors):
            a[_FIRST+i] = number, *QColor(color).getRgbF()[:3]
        return a.tobytes()

    def _code(self, p):
        shape = self.samples.shape[::-1]
        valid = ((p >= 0) & (p < 1.)).all(axis=-1)
        xyz = np.floor(np.clip(p*shape, 0., np.asarray(shape)-1)).astype(int)
        return np.where(valid, self.samples[tuple(np.moveaxis(xyz, -1, 0)[::-1])].astype(int), -1)

    def _ray(self, ray, x, y):
        start, direction, lo, hi, count = ray._range(x, y)
        output = np.full(count.shape, -1)
        active = output < 0
        for i in range(int(count.max(initial=0))):
            active &= i < count
            if not np.any(active):
                break
            t = lo+i*ray.step
            pos = start+direction*(t+.5*np.clip(hi-t, 0, ray.step))[..., None]
            codes = self._code(pos @ self.transform[:3, :3].T+self.transform[:3, 3])
            valid = active & self._visible(codes)
            output[valid] = codes[valid]
            active[valid] = False
        return output

    def _visible(self, codes):
        return np.isin(codes, [pair[0] for pair in self.colors]) if self.source.mask.kind == "label" else codes > 0

    def sample(self, part, x, y):
        ray = part.name == "spaceView"

        def read(u, v):
            return self._ray(part, u, v) if ray else self._code(part.coord(u, v))

        codes = read(x, y)
        visible = self._visible(codes)
        output = np.zeros((*codes.shape, 4))
        if not visible.any():
            return output
        mask = self.source.mask
        if mask.kind == "label":
            for number, color in self.colors:
                output[codes == number, :3] = QColor(color).getRgbF()[:3]
            weight = 1.
        else:
            output[..., :3] = QColor(self.colors[0][1]).getRgbF()[:3]
            weight = np.maximum(codes, 0)/mask.maximum
        opacity = 0. if self.style == "outline" else self.opacity
        if self.style != "fill":
            border = np.zeros(codes.shape, bool)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                other = read(x+dx*self.edge/part.rect.width(), y+dy*self.edge/part.rect.height())
                border |= other != codes if mask.kind == "label" else other <= 0
            opacity = np.where(border, 1., opacity)
        output[..., 3] = visible*opacity*weight
        return output


def mask_pass(view, base, matrix, edits, colors, style, opacity, edge):
    target = edits.mask.grid
    sections = planes(view, base, matrix, target)
    rays = tuple(part for part in getattr(base, "parts", ()) if part.name == "spaceView")
    if (not sections and not rays) or not colors:
        return None
    return MaskPass(edits, (view.width(), view.height()), texture_matrix(base.source, target, matrix),
                    sections+rays, colors, style, opacity, edge)
