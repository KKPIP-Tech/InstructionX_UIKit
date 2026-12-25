# -*- coding: utf-8 -*-
"""离散标签、独立二值段与分数掩膜。统计仅查看源样本和物理标定。"""

from dataclasses import dataclass

import numpy as np

from .documents import FrameRef, Volume
from .models import DocumentRef
from .source import MedicalError


@dataclass(frozen=True, slots=True)
class Segment:
    """编号使用原文件或宿主的稳定键，名称由调用者提供。"""

    number: int
    label: str
    algorithm: str = ""
    tracking_uid: str = ""
    cielab: tuple = ()

    def __post_init__(self):
        if (type(self.number) is not int or not 0 <= self.number <= 65535 or
                not isinstance(self.label, str) or not self.label):
            raise MedicalError("mask.segment")
        lab = tuple(self.cielab)
        if lab and (len(lab) != 3 or any(type(x) is not int or not 0 <= x <= 65535 for x in lab)):
            raise MedicalError("mask.color")
        object.__setattr__(self, "cielab", lab)


@dataclass(frozen=True, slots=True, eq=False)
class Segmentation:
    """一张互斥标签图，或一个独立段的二值或分数平面组。保留重叠段各自的原始码值。"""

    grid: FrameRef | Volume
    segments: tuple[Segment, ...]
    kind: str = "label"
    maximum: int = 1
    fraction: str = ""
    background: int | None = 0
    pixel_reference: DocumentRef | None = None

    def __post_init__(self):
        if (not isinstance(self.grid, (FrameRef, Volume)) or self.kind not in ("label", "binary", "fractional")
                or self.grid.slope != 1 or self.grid.intercept != 0):
            raise MedicalError("mask.grid")
        if isinstance(self.grid, FrameRef):
            if self.grid.pixels.ndim != 2 or self.grid.valid is not None:
                raise MedicalError("mask.grid")
        elif self.grid.voxels.ndim != 3:
            raise MedicalError("mask.grid")
        ref = self.pixel_reference
        if ref is not None and (not isinstance(ref, DocumentRef) or not isinstance(self.grid, FrameRef)):
            raise MedicalError("mask.reference")
        segments = tuple(self.segments)
        if not segments or not all(isinstance(s, Segment) for s in segments):
            raise MedicalError("mask.segment")
        numbers = {s.number for s in segments}
        if len(numbers) != len(segments):
            raise MedicalError("mask.segment")
        object.__setattr__(self, "segments", segments)
        a = self.samples
        if a.dtype.kind not in "biu" or type(self.maximum) is not int:
            raise MedicalError("mask.type")
        if self.kind == "label":
            if self.background is not None:
                if type(self.background) is not int or not 0 <= self.background <= 65535:
                    raise MedicalError("mask.background")
                numbers.add(self.background)
            if self.fraction or self.maximum != 1 or a.min() < 0 or a.max() > 65535:
                raise MedicalError("mask.label")
            valid = np.zeros(65536, dtype=bool)
            valid[list(numbers)] = True
            for section in self._slabs(a):
                if not valid[section.astype(np.uint16, copy=False)].all():
                    raise MedicalError("mask.unknown")
        else:
            if len(numbers) != 1 or self.background != 0 or 0 in numbers:
                raise MedicalError("mask.segment")
            if self.kind == "fractional":
                if self.fraction not in ("PROBABILITY", "OCCUPANCY") or not 1 <= self.maximum <= 255:
                    raise MedicalError("mask.fraction")
            elif self.fraction or self.maximum != 1:
                raise MedicalError("mask.binary")
            if a.min() < 0 or a.max() > self.maximum:
                raise MedicalError("mask.value")

    @staticmethod
    def _slabs(a):
        flat = a.reshape(-1)
        for i in range(0, a.size, 1 << 20):
            yield flat[i:i+(1 << 20)]

    @property
    def samples(self):
        """原始只读码值。概率和占有率均不转换为标签编号。"""
        return self.grid.voxels if isinstance(self.grid, Volume) else self.grid.pixels

    def statistics(self, segment):
        """对整份网格统计非零数和分数之和。概率和不解释为实体体积。"""
        return self._statistics(segment, self.samples)

    def _statistics(self, segment, data):
        if segment == self.background or not any(s.number == segment for s in self.segments):
            raise MedicalError("mask.segment")
        if self.kind == "label":
            count = sum(np.count_nonzero(slab == segment) for slab in self._slabs(data))
            weight = float(count)
        else:
            count = np.count_nonzero(data)
            weight = float(data.sum(dtype=np.float64))/self.maximum
        geometry = self.grid.geometry
        volume = area = None
        if (geometry.calibrated and geometry.unit == "mm" and self.fraction != "PROBABILITY"
                and not self.grid.dimensions.get("irregular") and not self.grid.dimensions.get("conflict")):
            matrix = geometry.affine[:3, :3]
            if isinstance(self.grid, FrameRef):
                area = weight*float(np.linalg.norm(np.cross(matrix[:, 0], matrix[:, 1])))
            elif not self.grid.dimensions.get("unknown_depth"):
                volume = weight*abs(float(np.linalg.det(matrix)))
        return dict(ref=self.grid.ref, segment=segment, count=int(count), weight=weight, fraction=self.fraction,
                    volume_mm3=volume, area_mm2=area)
