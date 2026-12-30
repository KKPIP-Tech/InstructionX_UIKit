# -*- coding: utf-8 -*-
"""连续、对称、对数和分段色标。只映射显示颜色，不替换探针原值。"""

from functools import lru_cache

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


@lru_cache(maxsize=64)
def _table(colors):
    """缓存精确的 RGBA 值，主题改变后自动使用新的键。"""
    offset = np.linspace(0,1,len(colors))
    samples = np.linspace(0,1,1024)
    out = np.stack([np.interp(samples,offset,col) for col in zip(*colors)],axis=-1)
    return out.round().astype(np.uint8).tobytes()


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
        fixed = previous is not None and not self.opt.get("auto",False)
        bounded = fixed or ("min" in self.opt and "max" in self.opt)
        # 整数全域已被显式量程覆盖时，无需再遍历每个体素。对数模式仍要排除非正值。
        limits = None
        if bounded and values.dtype.kind in "iu" and self.mode != "log":
            info = np.iinfo(values.dtype)
            a = float(self.opt.get("min",previous[0] if fixed else info.min))
            b = float(self.opt.get("max",previous[1] if fixed else info.max))
            if a <= info.min and b >= info.max:
                limits = info.min, info.max
        if limits is None:
            positive = valid & (values > 0) if self.mode == "log" else valid
            if values.size and positive.all():
                limits = values.min(),values.max()
        if fixed:
            low,high = previous
        elif "min" in self.opt and "max" in self.opt:
            low,high = self.opt["min"],self.opt["max"]
        elif limits is not None:
            low,high = limits
        elif positive.any():
            info = np.iinfo(values.dtype) if values.dtype.kind in "iu" else np.finfo(values.dtype)
            limits = (np.min(values,where=positive,initial=info.max),
                      np.max(values,where=positive,initial=info.min))
            low,high = limits
        else:
            low,high = (1.,10.) if self.mode=="log" else (0.,1.)
        low, high = float(self.opt.get("min", low)), float(self.opt.get("max", high))
        if not np.isfinite([low, high]).all() or low > high:
            raise ValueError("colorScale 量程无效")
        if self.mode == "log" and low <= 0:
            raise ValueError("对数下界必须为正数")
        if self.mode == "diverging":
            center = float(self.opt.get("center", 0))
            if not np.isfinite(center):
                raise ValueError("colorScale.center 需要有限数")
            delta = max(abs(center - low), abs(high - center)) or 1.
            low, high = center - delta, center + delta
        if low == high:
            high = low + max(1., abs(low) * .01)
        self.domain = low, high
        if limits is None:
            self.under = bool(np.any(positive & (values < low)))
            self.over = bool(np.any(positive & (values > high)))
        else:
            self.under = bool(limits[0]<low)
            self.over = bool(limits[1]>high)
        default = (palette[0], T("color.bg.elevated"), T("color.danger")) if self.mode == "diverging" else (
            palette[0], T("color.success"), T("color.warning"), T("color.danger"))
        colors = self.opt.get("colors", default)
        if not 2 <= len(colors) <= 256:
            raise ValueError("colorScale.colors 需要 2 至 256 个颜色")
        parsed = [QColor(c) for c in colors]
        if any(not c.isValid() for c in parsed):
            raise ValueError("colorScale.colors 包含无效颜色")
        self.opacity = float(opt.get("opacity", 1.))
        if not 0 <= self.opacity <= 1:
            raise ValueError("opacity 需要在 0 至 1 之间")
        self.lut = np.frombuffer(_table(tuple(c.getRgb() for c in parsed)),np.uint8).reshape(1024,4)

    def thresholds(self):
        """首尾与量程相等时，它们只定义区间边界。"""
        cuts = self.levels
        if len(cuts)>1 and (cuts[0],cuts[-1])==self.domain:
            return cuts[1:-1]
        return cuts

    def normalize(self, values):
        lo, hi = self.domain
        a = np.asarray(values, dtype=float)
        if self.mode == "log":
            return np.log(np.maximum(lo, a) / lo) / np.log(hi / lo)
        if self.mode == "piecewise":
            cuts = self.thresholds()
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


def reserve_scales(content, renderers):
    """只给可见且声明了色标的内置图层分配边栏，保留原有网格与图例边距。"""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QFontMetricsF
    from .axes import chart_font
    from .extensions import direct

    layers = []
    for layer in renderers:
        if layer.opt.get("type") in ("scatter","effectScatter","heatmap","map") and layer.chart._option.get("chartStyle") and not direct(layer):
            from .cartesian_style import enabled
            if not enabled(layer):
                continue
        elif not getattr(layer, "supports_scale", False) or not direct(layer):
            continue
        layer._scale_band = None
        if layer.visible and (layer.opt.get("colorScale") or {}).get("show"):
            layers.append(layer)
    if not layers or content.height() < 76:
        return
    fm = QFontMetricsF(chart_font(T("font.xs")))
    available = min(content.width() * .36, max(0., content.width() - 166.))
    if available < 18:
        return
    columns = max(1, min(len(layers), int(available // 74)))
    rows = (len(layers) + columns - 1) // columns
    width = min(available / columns, max(72., fm.horizontalAdvance("−8.888e+08") + 10.))
    height = content.height() / rows
    if height < 50:
        return
    content.setRight(content.right() - width * columns)
    for i, layer in enumerate(layers):
        layer._scale_band = QRectF(content.right() + (i % columns) * width,
                                   content.top() + i // columns * height, width, height)


def scale_rect(plot, band, scale):
    """绘制和悬停使用同一个色带矩形，含字体、单位与紧凑窗口的让位。"""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QFontMetricsF
    from .axes import chart_font

    fm = QFontMetricsF(chart_font(T("font.xs")))
    h = fm.height() + 2
    x = band.center().x()
    labeled = band.height() >= 4 * h + 24 and band.width() >= 38
    unit = str(scale.unit or "") if labeled and band.height() >= 7 * h else ""
    pad = 10 + (h if labeled else 0)
    top = max(band.top() + pad, plot.top())
    bottom = min(band.bottom() - pad - (h if unit else 0), plot.bottom())
    if bottom <= top + 12:
        top, bottom = band.top() + pad, band.bottom() - pad - (h if unit else 0)
    bar = QRectF(x - 6, top, 12, bottom - top) if bottom > top else QRectF()
    return bar, fm, h, labeled, unit


def draw_scale(geom, band, scale):
    """色带与标尺采用数据的实际映射，分段色带关闭线性滤波。"""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from .primitives import Geometry, path_of

    margin = geom.margin = Geometry(band)
    bar, fm, h, labeled, unit = scale_rect(geom.plot,band,scale)
    if bar.isEmpty():
        return
    top, bottom, x = bar.top(), bar.bottom(), bar.center().x()
    lo, hi = scale.domain
    ramp = scale.lut[::-1]
    if scale.mode == "piecewise":
        values = np.linspace(hi, lo, len(ramp), endpoint=False) - (hi - lo) / (2 * len(ramp))
        ramp = scale.rgba(values, np.ones(len(values), bool))
    margin.texture(bar, image_of(ramp[:, None, :]), smooth=scale.mode != "piecewise")
    for y, sign, flag, key, color in ((top, -1, scale.over, "over", ramp[0]),
                                      (bottom, 1, scale.under, "under", ramp[-1])):
        if flag:
            marker = [QPointF(x - 6, y), QPointF(x + 6, y), QPointF(x, y + sign * 7)]
            margin.shape(path_of(marker, True), ink(scale.opt.get(key), QColor(*color.tolist())))
    if not labeled:
        return
    def label(y, text):
        rect = QRectF(band.left() + 1, y, band.width() - 2, h)
        display = fm.elidedText(text, Qt.ElideRight, int(rect.width()))
        margin.label(rect, display)
    label(top - h - 8, f"{hi:.4g}")
    label(bottom + 8, f"{lo:.4g}")
    if unit:
        label(bottom + 8 + h, unit)
