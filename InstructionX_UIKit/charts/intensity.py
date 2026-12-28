# -*- coding: utf-8 -*-
"""连续、对称、对数和分段色标。只映射显示颜色，不替换探针原值。"""

import numpy as np
from PySide6.QtGui import QColor, QImage

from ..theme import T
from .field_data import ordered
from .primitives import ink


def image_of(rgba):
    src = np.ascontiguousarray(rgba, np.uint8)
    if src.ndim != 3 or src.shape[2] != 4 or not src.size:
        raise ValueError("图层需要非空的四通道数组")
    image = QImage(src.data, src.shape[1], src.shape[0], src.strides[0], QImage.Format_RGBA8888)
    return image.copy()


class Scale:
    def __init__(self, opt, values, valid, palette, previous=None):
        self.opt = opt.get("colorScale") or {}
        self.mode = self.opt.get("type", "linear")
        if self.mode not in ("linear", "log", "diverging", "piecewise"):
            raise ValueError("colorScale.type 不受支持")
        self.levels = ordered(self.opt.get("levels", opt.get("levels", [])), "levels")
        if self.mode == "piecewise" and len(self.levels) < 1:
            raise ValueError("分段色标至少需要一个级别")
        self.unit = self.opt.get("unit", opt.get("unit", ""))
        positive = valid & (values > 0) if self.mode == "log" else valid
        if previous is not None and not self.opt.get("auto", False):
            low, high = previous
        elif np.any(positive):
            domain = values[positive]
            low, high = float(np.min(domain)), float(np.max(domain))
        else:
            low, high = (1., 10.) if self.mode == "log" else (0., 1.)
        low, high = float(self.opt.get("min", low)), float(self.opt.get("max", high))
        if not np.isfinite([low, high]).all() or low > high:
            raise ValueError("colorScale 量程无效")
        if self.mode == "log" and low <= 0:
            raise ValueError("对数下界必须为正数")
        if self.mode == "diverging":
            center = float(self.opt.get("center", 0))
            delta = max(abs(center - low), abs(high - center))
            low, high = center - delta, center + delta
        if low == high:
            high = low + max(1., abs(low) * .01)
        self.domain = low, high
        default = (palette[0], T("color.bg.elevated"), T("color.danger")) if self.mode == "diverging" else (
            palette[0], T("color.success"), T("color.warning"), T("color.danger"))
        colors = self.opt.get("colors", default)
        if not 2 <= len(colors) <= 256:
            raise ValueError("colorScale.colors 需要 2 至 256 个颜色")
        self._colors = np.array([QColor(c).getRgb() for c in colors])
        if any(not QColor(c).isValid() for c in colors):
            raise ValueError("colorScale.colors 包含无效颜色")
        self.opacity = float(opt.get("opacity", 1.))
        if not 0 <= self.opacity <= 1:
            raise ValueError("opacity 需要在 0 至 1 之间")
        offset = np.linspace(0, 1, len(colors))
        self.lut = np.stack([np.interp(np.linspace(0, 1, 1024), offset, col)
                             for col in self._colors.T], axis=-1).round().astype(np.uint8)

    def normalize(self, values):
        lo, hi = self.domain
        a = np.asarray(values, dtype=float)
        if self.mode == "log":
            return np.log(np.maximum(lo, a) / lo) / np.log(hi / lo)
        if self.mode == "piecewise":
            cuts = self.levels
            if len(cuts) > 1 and cuts[0] == lo and cuts[-1] == hi:
                cuts = cuts[1:-1]
            return np.searchsorted(cuts, a, side="right") / max(1, len(cuts))
        return (a - lo) / (hi - lo)

    def rgba(self, values, valid):
        values = np.asarray(values)
        valid = np.asarray(valid) & np.isfinite(values)
        lo, hi = self.domain
        fraction = self.normalize(np.where(valid, values, lo))
        indices = np.rint(np.clip(fraction, 0, 1) * (len(self.lut) - 1)).astype(np.intp)
        pixels = self.lut[indices]
        for key, cond in (("under", values < lo), ("over", values > hi)):
            if self.opt.get(key) is not None:
                pixels[cond] = ink(self.opt[key]).getRgb()
        if self.mode == "log":
            pixels[values <= 0] = ink(self.opt.get("nonPositive"), T("color.border")).getRgb()
        missing = self.opt.get("missingColor")
        pixels[~valid] = (0, 0, 0, 0) if missing is None else ink(missing).getRgb()
        if self.opacity < 1:
            pixels[..., 3] = np.rint(pixels[..., 3] * self.opacity)
        return pixels

    def color(self, value):
        return QColor(*self.rgba(np.array([value]), np.array([True]))[0].tolist())
