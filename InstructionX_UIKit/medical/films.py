# -*- coding: utf-8 -*-
"""以独立片位键和原片引用维护投照片。牙位由调用者明确给出。"""

from dataclasses import dataclass, replace
from math import hypot, isfinite

import numpy as np

from ._teeth import convert
from .documents import FrameRef
from .source import MedicalError


@dataclass(frozen=True, slots=True)
class DentalFilm:
    """一张原片或一个空片位。可选局部框用零基源像素中心列、行、宽度、高度表示。"""

    key: str
    frame: FrameRef | None
    teeth: tuple = ()
    mode: str = "intraoral"
    arch: str = ""
    side: str = ""
    rotation: int = 0
    mirror: bool = False
    patient_plane: bool = False
    regions: tuple = ()
    title: str = ""

    def __post_init__(self):
        if (not isinstance(self.key, str) or not self.key or self.mode not in ("intraoral", "panoramic")
                or self.arch not in ("upper", "lower", "") or self.side not in ("right", "left", "front", "")
                or type(self.rotation) is not int or self.rotation % 90 or type(self.mirror) is not bool
                or type(self.patient_plane) is not bool):
            raise MedicalError("film.slot")
        f = self.frame
        if f is not None and (not isinstance(f, FrameRef) or f.dimensions.get("intent") == "FOR PROCESSING"
                              or f.dimensions.get("voi", "LINEAR") != "LINEAR"
                              or f.window and f.window[1] < 1
                              or f.pixels.ndim == 3 and f.pixels.dtype != np.uint8):
            raise MedicalError("film.frame")
        if f and (pitch := f.dimensions.get("detector_spacing")) is not None:
            if (not isinstance(pitch, (list, tuple)) or len(pitch) != 2
                    or not all(isinstance(p, (int, float)) and isfinite(p) and p > 0 for p in pitch)):
                raise MedicalError("film.spacing")
        object.__setattr__(self, "teeth", tuple(convert(t, "FDI") for t in self.teeth))
        object.__setattr__(self, "rotation", self.rotation % 360)
        object.__setattr__(self, "regions", tuple(tuple(r) for r in self.regions))
        if len(set(self.teeth)) != len(self.teeth) or (not f and (self.teeth or self.regions)):
            raise MedicalError("film.teeth")
        if len(self.regions) > 128:
            raise MedicalError("film.regions")
        for rect in self.regions:
            if len(rect) != 4 or not all(map(isfinite, rect)):
                raise MedicalError("film.regions")
            x, y, w, h = rect
            if min(x, y) < -.5 or min(w, h) <= 0 or x+w > f.pixels.shape[1] or y+h > f.pixels.shape[0]:
                raise MedicalError("film.regions")

    @property
    def calibrated(self):
        """必须有同平面确认和可信的毫米标尺。分辨率或探测器间距本身不足以量测。"""
        f = self.frame
        return bool(f and self.patient_plane and f.allows("geometry")
                    and f.geometry.calibrated and f.geometry.unit == "mm"
                    and not f.dimensions.get("conflict")
                    and (not f.dimensions.get("projection") or f.dimensions.get("patient_spacing")))

    def distance(self, start, end):
        """以原图坐标求两点间隔，返回数值、单位和校准依据。"""
        f = self.frame
        if not f or len(start) != 2 or len(end) != 2:
            raise MedicalError("film.point")
        h, w = f.pixels.shape[:2]
        for x, y in (start, end):
            if not -.5 <= x < w-.5 or not -.5 <= y < h-.5:
                raise MedicalError("film.point")
        dx, dy = end[0]-start[0], end[1]-start[1]
        if self.calibrated:
            value = float(np.linalg.norm(f.geometry.affine[:3, :2] @ (dx, dy)))
            return value, "mm", f.geometry.calibration
        return hypot(dx, dy), "px", ""

    def at(self, key):
        """移动原片与附属元数据。只更改目标片位键。"""
        return replace(self, key=key)
