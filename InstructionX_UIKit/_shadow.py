# -*- coding: utf-8 -*-
"""按设备像素柔化透明剪影，供动画和浮层共用。"""

from bisect import bisect_left
from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap


def _radii(maximum: int) -> list[int]:
    """由小到大的卷积支撑半径，小半径密集，宽光晕复用前档。"""
    radii = [maximum]
    while radii[-1]:
        radius = radii[-1]
        radii.append(radius - max(1, round(radius * 0.35)))
    return radii[::-1]


def _spread(source: QImage, distance: int) -> QImage:
    """水平、垂直各做一次对称的 1:2:1 卷积，全程保留原始分辨率。

    每次平移半叠加与反向半叠加成对出现，重心不移动。调用者保证边缘
    有完整的透明留白，四个方向最远各扩展 distance 个设备像素。
    """
    for dx, dy in ((distance, 0), (-distance, 0), (0, distance), (0, -distance)):
        result = source.copy()
        painter = QPainter(result)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.setOpacity(0.5)
        painter.drawImage(dx, dy, source)
        # 反向平移的末端在源图之外，drawImage 会直接跳过。用透明像素
        # 补齐卷积，否则右侧和底部会多留一条较深的色带。
        painter.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        if dx < 0:
            painter.fillRect(result.width() + dx, 0, -dx, result.height(), Qt.white)
        if dy < 0:
            painter.fillRect(0, result.height() + dy, result.width(), -dy, Qt.white)
        painter.end()
        source = result
    return source


@lru_cache(maxsize=16)
def _palette(rgba: int) -> tuple[int, ...]:
    rgb, alpha = rgba & 0xFFFFFF, rgba >> 24
    return tuple(rgb | ((i * alpha + 127) // 255 << 24) for i in range(256))


def colorize(mask: QImage, color: QColor) -> QImage:
    """把 8 位透明度作为色表下标，在合成时保留指定颜色自身的透明度。"""
    image = QImage(mask)
    image.reinterpretAsFormat(QImage.Format_Indexed8)
    image.setColorTable(_palette(color.rgba()))
    return image.convertToFormat(QImage.Format_ARGB32_Premultiplied)


class ShadowFrames:
    """单次快照持有的单通道缓存。总档数和驻留字节均受限。"""

    MAX_LEVELS = 16
    MAX_BYTES = 8 * 1024 * 1024

    def __init__(self, pixmap: QPixmap, margin: int):
        self._dpr = pixmap.devicePixelRatio()
        # 以下图像一律使用设备像素，避免 drawImage 再把剪影除以 DPR。
        pad = round(margin * self._dpr)
        source = pixmap.toImage().convertToFormat(QImage.Format_Alpha8)
        source.setDevicePixelRatio(1.0)
        self._mask = source.copy(-pad, -pad, source.width() + 2 * pad,
                                 source.height() + 2 * pad)
        self._radii = _radii(pad)
        self._levels = {}
        self._capacity = min(self.MAX_LEVELS,
                             self.MAX_BYTES // max(1, self._mask.sizeInBytes()))

    def _level(self, radius: int) -> QImage:
        if radius in self._levels:
            return self._levels[radius]
        start = max((key for key in self._levels if key < radius), default=0)
        mask = self._levels.get(start, self._mask)
        for end in self._radii:
            if end > radius:
                break
            if end > start:
                mask = _spread(mask, end - start)
                start = end
                if self._capacity:
                    if len(self._levels) >= self._capacity:
                        del self._levels[next(iter(self._levels))]
                    self._levels[end] = mask
        return mask

    def frame(self, radius: float, color: QColor) -> QImage:
        """在相邻档间按半径插值，避免半径取整引起呼吸跳变。"""
        value = min(self._radii[-1], max(0.0, radius * self._dpr))
        index = bisect_left(self._radii, value)
        high = self._radii[index]
        if high == value:
            mask = self._level(high)
        else:
            low = self._radii[index - 1]
            mask = self._level(low).copy()
            upper = self._level(high)
            painter = QPainter(mask)
            painter.setCompositionMode(QPainter.CompositionMode_Source)
            painter.setOpacity((value - low) / (high - low))
            painter.drawImage(0, 0, upper)
            painter.end()
        image = colorize(mask, color)
        image.setDevicePixelRatio(self._dpr)
        return image
