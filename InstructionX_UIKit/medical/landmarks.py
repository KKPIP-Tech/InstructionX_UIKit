# -*- coding: utf-8 -*-
"""有方向的点对复核。成对位置、变换和真实毫米差值独立于屏幕缩放。"""

from dataclasses import dataclass, replace
from math import isfinite

import numpy as np

from .registration import SpatialMapping
from .source import MedicalError


def _xyz(point):
    if point is None:
        return None
    try:
        coords = tuple(map(float, point))
    except (TypeError, ValueError):
        raise MedicalError("landmark.point") from None
    if len(coords) != 3 or not all(isfinite(v) for v in coords):
        raise MedicalError("landmark.point")
    return coords


@dataclass(frozen=True, slots=True)
class LandmarkPair:
    """同一键下的左右世界坐标，任意一侧缺失时不计算残差。"""

    key: str
    left: tuple | None = None
    right: tuple | None = None
    revision: int = 0

    def __post_init__(self):
        if (not isinstance(self.key, str) or not self.key.strip() or type(self.revision) is not int
                or self.revision < 0):
            raise MedicalError("landmark.key")
        object.__setattr__(self, "left", _xyz(self.left))
        object.__setattr__(self, "right", _xyz(self.right))

    @property
    def complete(self):
        """仅表示两端都已录入。"""
        return self.left is not None and self.right is not None

    def residual(self, left, right, mapping):
        """右侧世界点减去左侧经显式矩阵映射后的点。向量和长度均为毫米。"""
        if not self.complete or not isinstance(mapping, SpatialMapping) or not mapping.accepts(left, right):
            return None
        predicted = mapping.map_world(left, right, self.left)
        delta = np.asarray(self.right)-predicted
        return dict(predicted=tuple(map(float, predicted)), vector=tuple(map(float, delta)),
                    distance=float(np.linalg.norm(delta)), revision=mapping.revision)

    def update(self, side, point, *, expected):
        """按单侧修订替换或清除端点，不继承旧残差。"""
        if side not in ("left", "right") or expected != self.revision:
            raise MedicalError("landmark.stale")
        return replace(self, **{side: point}, revision=self.revision+1)
