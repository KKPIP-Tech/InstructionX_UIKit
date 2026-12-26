# -*- coding: utf-8 -*-
"""非预乘颜色曲线。软件绘制、编辑器与设备查找表共享节点和插值约定。"""

from dataclasses import dataclass

import numpy as np
from PySide6.QtGui import QColor

from .models import readonly
from .source import MedicalError

MAX_NODES = 64
INTERPOLATION = ("linear", "step", "smooth")


def curve_points(points):
    """位置按标量域归一化；相邻位置必须在设备精度下可区分。"""
    result = []
    for x, color, alpha in points:
        if (len(result) >= MAX_NODES or not 0 <= x <= 1 or not 0 <= alpha <= 1
                or result and np.float32(x) <= np.float32(result[-1][0])):
            raise MedicalError("volume.transfer")
        c = QColor(color)
        if not c.isValid():
            raise MedicalError("volume.color")
        result.append((float(x), c.name(), float(alpha)))
    if len(result) < 2 or result[0][0] != 0. or result[-1][0] != 1.:
        raise MedicalError("volume.transfer")
    return tuple(result)


def node_array(points):
    return np.array([(x, *QColor(c).getRgbF()[:3], a) for x, c, a in points])


def interpolate(nodes, grey, mode):
    i = np.clip(np.searchsorted(nodes[:, 0], grey, side="right"), 1, len(nodes)-1)
    left, right = nodes[i-1], nodes[i]
    t = np.clip((grey-left[..., 0])/(right[..., 0]-left[..., 0]), 0., 1.)
    if mode == 1:
        t = np.floor(t)
    elif mode == 2:
        t = t*t*(3-2*t)
    return left[..., 1:]+t[..., None]*(right[..., 1:]-left[..., 1:])


@dataclass(frozen=True, slots=True)
class TransferCurve:
    """有版本的归一化三元组序列。首末分别为 0、1，透明度与颜色独立。"""

    points: tuple
    interpolation: str = "linear"
    revision: int = 0

    def __post_init__(self):
        if self.interpolation not in INTERPOLATION:
            raise MedicalError("volume.interpolation")
        if type(self.revision) is not int or self.revision < 0:
            raise MedicalError("volume.revision")
        object.__setattr__(self, "points", curve_points(self.points))

    def sample(self, positions):
        """按标量位置查询 RGBA 浮点数，范围外保持端点值。"""
        values = np.asarray(positions, float)
        if not np.isfinite(values).all():
            raise MedicalError("volume.position")
        return interpolate(node_array(self.points), values, INTERPOLATION.index(self.interpolation))

    def table(self, size=4096):
        """均匀采样含两个端点，返回不可变的单精度 RGBA 数组。"""
        if type(size) is not int or not 2 <= size <= 65536:
            raise MedicalError("volume.table")
        return readonly(self.sample(np.linspace(0., 1., size)), dtype=np.float32)
