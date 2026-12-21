# -*- coding: utf-8 -*-
"""按当前绘制设备的实际像素裁切图片，单个控件只保留一份缩放结果。"""

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPixmap


class CoverPixmap:
    """按源图像素居中裁切，避免全景图片在控件外生成巨大的缩放位图。"""

    def __init__(self):
        self.clear()

    def clear(self) -> None:
        self._key = None
        self._image = QPixmap()

    def draw(self, painter: QPainter, rect: QRect, source: QPixmap) -> None:
        if rect.isEmpty() or source.isNull():
            return
        dpr = painter.device().devicePixelRatioF()
        key = (source.cacheKey(), rect.width(), rect.height(), dpr)
        if key != self._key:
            size = rect.size()
            crop = size.scaled(source.size(), Qt.KeepAspectRatio).expandedTo(QSize(1, 1))
            if crop != source.size():
                area = QRect((source.width() - crop.width()) // 2,
                             (source.height() - crop.height()) // 2,
                             crop.width(), crop.height())
                source = source.copy(area)
            pixels = (size * dpr).expandedTo(QSize(1, 1))
            self._image = source.scaled(pixels, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self._image.setDevicePixelRatio(dpr)
            self._key = key
        painter.drawPixmap(QRectF(rect), self._image, QRectF(self._image.rect()))
