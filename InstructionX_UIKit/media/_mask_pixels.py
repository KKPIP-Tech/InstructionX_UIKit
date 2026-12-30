# -*- coding: utf-8 -*-
"""源像素蒙版脏区。只保存上一版几何和范围，覆盖纹理归各自的 RHI 设备所有。"""

from dataclasses import dataclass
from math import ceil

import numpy as np
from PySide6.QtCore import QRect, QRectF
from PySide6.QtGui import QTransform

from .masks import mask_coverage, mask_combine


def _grow(rect, margin):
    return rect.adjusted(-margin, -margin, margin, margin)


def _bounds(mask):
    radius = ceil(abs(mask.expand_px)+mask.feather_px)+2
    return _grow(mask.path().controlPointRect().toAlignedRect(), radius)


def _changes(old, new):
    """一处节点移动只改变前后两段之间的奇偶填充。扩边运算可能重构整条路径。"""
    if old is new or old == new:
        return QRect()
    if (old.id != new.id or old.combine != new.combine or old.inverted != new.inverted or
            old.inverted and old.opacity != new.opacity):
        return None
    if (old.expand_px or new.expand_px or old.opacity != new.opacity or
            old.feather_px != new.feather_px or len(old.nodes) != len(new.nodes)):
        return _bounds(old).united(_bounds(new))
    indices = {j for i, (a, b) in enumerate(zip(old.nodes, new.nodes))
               if a is not b and a != b for j in (i, (i-1) % len(old.nodes))}
    if not indices:
        return QRect()
    points = [pt for m in (old, new) for i in indices for pt in m.segment(i)]
    xs, ys = zip(*points)
    box = QRectF(min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys))
    return _grow(box.toAlignedRect(), ceil(new.feather_px)+2)


def _tile(mask, rect, canvas):
    # 先扩充羽化读取范围，滤波后再截取写入区。源边界外严格补零。
    area = _grow(rect, round(mask.feather_px)).intersected(canvas)
    shift = QTransform.fromTranslate(-area.x(), -area.y())
    data = mask_coverage((mask,), area.size().toTuple(), shift)
    return data[_slice(rect, area)]


def _slice(rect, parent):
    x = rect.x()-parent.x()
    y = rect.y()-parent.y()
    return np.s_[y:y+rect.height(), x:x+rect.width()]


@dataclass(frozen=True, slots=True)
class CoveragePatch:
    area: QRect
    pixels: bytes


class Coverage:
    """单个源平面的增量更新。路径重排、反选、尺寸变化或设备重建时完整重画。"""

    def __init__(self):
        self.canvas = QRect()
        self.paths = ()
        self.bounds = ()

    def update(self, masks, size):
        paths = tuple(m for m in masks if m.closed)
        canvas = QRect(0, 0, *size)
        if canvas != self.canvas or len(paths) != len(self.paths):
            area = canvas
        else:
            area = QRect()
            for old, new in zip(self.paths, paths):
                dirty = _changes(old, new)
                if dirty is None:
                    area = canvas
                    break
                area = area.united(dirty)
            area = area.intersected(canvas)
        bounds = tuple(self.bounds[i] if i < len(self.paths) and mask is self.paths[i] else _bounds(mask)
                       for i, mask in enumerate(paths))
        patch = None
        if not area.isEmpty():
            pixels = self._compose(area, canvas, paths, bounds)
            patch = CoveragePatch(area, pixels)
        self.paths, self.bounds, self.canvas = paths, bounds, canvas
        return patch

    @staticmethod
    def _compose(area, canvas, paths, boxes):
        # 普通叠加只需读写相交部分。其余组合须保留区域外的反选常量和相交清零语义。
        result = np.zeros((area.height(), area.width()), np.float32)
        for index, (mask, box) in enumerate(zip(paths, boxes)):
            op = mask.combine if index else "add"
            rect = area.intersected(box)
            outside = mask.opacity if mask.inverted else 0.
            if rect.isEmpty():
                if outside or op == "intersect":
                    result = mask_combine(result, outside, op)
                continue
            region = _slice(rect, area)
            data = _tile(mask, rect, canvas)
            if not outside and op != "intersect":
                result[region] = mask_combine(result[region], data, op)
            else:
                inside = mask_combine(result[region], data, op)
                result = mask_combine(result, outside, op)
                result[region] = inside
        np.clip(result, 0, 1, out=result)
        result *= 255
        np.rint(result, out=result)
        return result.astype(np.uint8).tobytes()
