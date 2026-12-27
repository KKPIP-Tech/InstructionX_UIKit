# -*- coding: utf-8 -*-
"""多维影像的稀疏索引。坐标以轴声明顺序为准，可以保留重复帧作核查。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from .models import DocumentRef
from .source import MedicalError


@dataclass(frozen=True, slots=True)
class DimensionAxis:
    """维度标题由宿主命名。保留取值标签与单位，按零基索引寻址。"""

    key: str
    labels: tuple[str, ...]
    title: str = ""
    unit: str = ""
    spatial: bool = False

    def __post_init__(self):
        labels = tuple(self.labels)
        if (not self.key or not labels or not all(isinstance(t, str) and t for t in labels)
                or not all(isinstance(t, str) for t in (self.key, self.title, self.unit))):
            raise MedicalError("dimension.axis")
        object.__setattr__(self, "labels", labels)


class DimensionIndex:
    """按源帧引用建立只读组合表，未出现的组合不分配矩阵空间。"""

    __slots__ = ("_axes", "_revision", "_records", "_token", "_coords")

    def __init__(self, axes, frames, *, revision=0):
        axes = tuple(axes)
        if (not axes or len(axes) > 32 or not all(isinstance(a, DimensionAxis) for a in axes) or
                len({axis.key for axis in axes}) != len(axes) or sum(axis.spatial for axis in axes) > 1
                or type(revision) is not int or revision < 0):
            raise MedicalError("dimension.axes")
        self._axes, self._revision = axes, revision
        self._coords = MappingProxyType({a.key: i for i, a in enumerate(axes)})
        grouped = {}
        token = None
        for coordinate, ref in (frames.items() if isinstance(frames, Mapping) else frames):
            key = self.coordinate(coordinate)
            if not isinstance(ref, DocumentRef):
                raise MedicalError("dimension.reference")
            if token is None:
                token = ref.token
            if token != ref.token:
                raise MedicalError("dimension.source")
            grouped.setdefault(key, []).append(ref)
        if not grouped:
            raise MedicalError("dimension.empty")
        self._records = MappingProxyType({key: tuple(items) for key, items in grouped.items()})
        self._token = token

    @property
    def axes(self):
        """以输入顺序返回不可变轴定义。"""
        return self._axes

    @property
    def revision(self):
        """该维度表的宿主修订号。"""
        return self._revision

    @property
    def token(self):
        """所有帧共同的来源标识与代次。"""
        return self._token

    @property
    def records(self):
        """稀疏组合到全部候选源帧的只读映射，冲突时保留各候选。"""
        return self._records

    def coordinate(self, indices):
        """按映射或完整下标序列解析坐标，轴缺失或越界时拒绝。"""
        if isinstance(indices, Mapping):
            if self._coords.keys() != indices.keys():
                raise MedicalError("dimension.keys")
            indices = tuple(indices[k] for k in self._coords)
        else:
            indices = tuple(indices)
        if len(indices) != len(self._axes) or any(
                type(i) is not int or not 0 <= i < len(axis.labels)
                for i, axis in zip(indices, self._axes)):
            raise MedicalError("dimension.range")
        return indices

    def candidates(self, indices):
        """空元组表示缺帧，多个引用表示冲突。"""
        return self._records.get(self.coordinate(indices), ())

    def resolve(self, indices):
        """只返回唯一候选，冲突和缺帧均不可用。"""
        candidates = self.candidates(indices)
        return candidates[0] if len(candidates) == 1 else None

    def values(self, indices):
        """返回可传给选择器的轴键与下标映射。"""
        return dict(zip(self._coords, self.coordinate(indices)))
