# -*- coding: utf-8 -*-
"""视频波形的显示投影。原统计保持不变，缩小时先按物理列和码值合桶，再决定迹线亮度。"""

from dataclasses import dataclass

import numpy as np
from PySide6.QtGui import QImage

from ._surface import ink


def _edges(first, end, maximum):
    n = min(end-first, max(1, int(maximum)))
    return first+(np.arange(n+1, dtype=np.int64)*(end-first)+n-1)//n


def _ceil(x, d):
    return (int(x)+int(d)-1)//int(d)


@dataclass(frozen=True, slots=True, eq=False)
class Trace:
    """同一组边界用于纹理和探针。输入和输出的行都由低码向高码排列。"""

    counts: np.ndarray
    cols: np.ndarray
    rows: np.ndarray
    levels: int
    samples: np.ndarray

    @classmethod
    def project(cls, data, codes, lo, hi, width, height):
        # 每个桶代表 [ceil(i*N/H), ceil((i+1)*N/H))。不得把黑白参考外的桶压在端点。
        raw = data[None, ...] if data.ndim == 2 else data
        levels, columns = raw.shape[-2:]
        first = lo*levels//codes
        end = hi*levels//codes+1
        rows = _edges(first, end, height)
        cols = _edges(0, columns, width)
        totals = raw[0].sum(axis=0, dtype=np.uint64)
        values = raw[:, first:end]
        if len(rows)-1 < end-first:
            values = np.add.reduceat(values, rows[:-1]-first, axis=1, dtype=np.uint64)
        if len(cols)-1 < columns:
            totals = np.add.reduceat(totals, cols[:-1])
            values = np.add.reduceat(values, cols[:-1], axis=2, dtype=np.uint64)
        return cls(values, cols, rows, levels, totals)

    def strength(self, gain):
        # 各色通道共用当前源列样本数与桶宽。明亮小区域不会压暗整帧，未命中处保持透明。
        # 用平滑肩部保留高密度层次。缺列不推测，切换量程也不重新归一化可见峰值。
        pixels = np.maximum(1, self.samples).astype(np.float32)
        factor = (gain*self.levels/6)/pixels
        energy = self.counts.astype(np.float32)
        energy *= factor
        energy /= np.diff(self.rows).astype(np.float32)[None, :, None]
        return -np.expm1(-energy)

    def texture(self, gain, *, overlay=False, envelope=False):
        power = self.strength(gain)
        channels, h, w = power.shape
        if envelope:
            # 逐通道只提亮本帧实际命中的上下界。空列不连线，不能把越界样本折回参考线。
            present = self.counts != 0
            planes, cols = np.nonzero(present.any(axis=1))
            low = np.argmax(present, axis=1)[planes, cols]
            high = h-1-np.argmax(present[:, ::-1], axis=1)[planes, cols]
            for rows in (low, high):
                index = planes, rows, cols
                power[index] = np.maximum(power[index], -np.expm1(-gain*1.35))
        if overlay:
            # 同一位置的三路是真实加色。等强 RGB 同时命中时呈中性灰白，未命中处网格可见。
            image = QImage(w, h, QImage.Format_RGBA8888)
            rgba = np.frombuffer(image.bits(), np.uint8).reshape(h, w, 4)[::-1]
            peak = power.max(axis=0)
            rgba[..., 3] = np.maximum(peak > 0, np.rint(peak*255))
            rgba[..., :3] = np.rint(np.moveaxis(power, 0, -1)*(255/np.where(peak > 0, peak, 1))[..., None])
            return image
        image = QImage(w*channels, h, QImage.Format_RGBA8888)
        rgba = np.frombuffer(image.bits(), np.uint8).reshape(h, image.width(), 4)[::-1]
        colors = ("red", "green", "blue") if channels == 3 else ("luma",)
        for i, name in enumerate(colors):
            part = rgba[:, i*w:(i+1)*w]
            part[..., :3] = ink("media.scope."+name).getRgb()[:3]
            part[..., 3] = np.maximum(power[i] > 0, np.rint(power[i]*255))
        return image

    def locate(self, x, code, span, codes, channel=0):
        """将区域内源列与码值定位到命中桶中心。缺测和越界不画标记。"""
        col = x*int(self.cols[-1])//span
        row = code*self.levels//codes
        if not (0 <= col < self.cols[-1] and self.rows[0] <= row < self.rows[-1]):
            return None
        ix = int(np.searchsorted(self.cols, col, side="right"))-1
        iy = int(np.searchsorted(self.rows, row, side="right"))-1
        if not self.counts[channel, iy, ix]:
            return None
        return (ix+.5)/self.counts.shape[2], (iy+.5)/self.counts.shape[1]

    def hit(self, x, y, start, span, codes):
        """返回原片列区间、码值区间及同一像素内各通道的真实样本计数。"""
        _, height, width = self.counts.shape
        col = min(width-1, max(0, int(x*width)))
        row = min(height-1, max(0, int(y*height)))
        domain = tuple(start+_ceil(int(t)*span, self.cols[-1]) for t in self.cols[col:col+2])
        values = tuple(_ceil(int(t)*codes, self.levels) for t in self.rows[row:row+2])
        return domain, values, tuple(map(int, self.counts[:, row, col]))
