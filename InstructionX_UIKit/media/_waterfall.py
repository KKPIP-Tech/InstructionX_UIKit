# -*- coding: utf-8 -*-
"""瀑布环形纹理。只更新新行，在物理环绕位置拆成至多两段。"""

import numpy as np
from PySide6.QtCanvasPainter import QCanvasPainter
from PySide6.QtCore import QPoint, QRectF, QSize
from PySide6.QtGui import (
    QImage, QRhiCommandBuffer, QRhiTexture, QRhiTextureSubresourceUploadDescription,
    QRhiTextureUploadDescription, QRhiTextureUploadEntry,
)
from shiboken6 import isValid

from ._surface import _Canvas, ink


def _parts(first, count, height):
    split = min(height-first, count)
    if split:
        yield first, split
    if split < count:
        yield 0, count-split


def palette():
    stops = [ink(t).getRgb() for t in ("bg.subtle", "primary", "success", "warning", "danger")]
    return np.array([np.interp(np.linspace(0, 4, 256), np.arange(5), values)
                     for values in zip(*stops)], dtype=np.uint8).T.copy()


class RowImage:
    def __init__(self):
        self.key = self.data = None
        self.generation = -1
        self.uploaded = self.writes = 0

    def sync(self, history, columns, bounds):
        colors = palette()
        key = history, columns, bounds, colors.tobytes()
        rows, width = history.capacity, columns.width
        n = min(history.generation-self.generation, rows)
        if width*rows > 32*1024*1024:
            raise ValueError("瀑布视图纹理超出 128 MiB 上限")
        if self.key != key or n < 0:
            self.data = np.zeros((rows, width, 4), dtype=np.uint8)
            self.key = key
            n = rows
        if not n:
            return ()
        low, high = bounds
        for offset in range(n):
            record = history.at(offset)
            row = self.data[(history.first+offset) % rows]
            if record:
                levels = columns.raster(record.levels)
                indices = np.clip((levels-low)*(255/(high-low)), 0, 255).astype(np.uint8)
                row[:] = colors[indices]
            else:
                row.fill(0)
        self.generation = history.generation
        return tuple(_parts(history.first, n, rows))

    def draw(self, p, target, history, columns, bounds):
        if not p.gpu:
            self.sync(history, columns, bounds)
        height, width = self.data.shape[:2]
        if not p.gpu:
            img = QImage(self.data.data, width, height, width*4, QImage.Format_RGBA8888)
        y = target.y()
        for row, count in _parts(history.first, height, height):
            h = target.height()*count/height
            src = QRectF(0, row, width, count)
            dst = QRectF(target.x(), y, target.width(), h)
            if p.gpu:
                p.p.drawImage(p.canvas.row_image, src, dst)
            else:
                p.image(dst, img, src)
            y += h


class WaterfallCanvas(_Canvas):
    """在 Qt 打开绘制通道前更新纹理，Canvas 负责其余图元和文字。"""

    def __init__(self, parent):
        self.texture_rows = self.row_image = self._device_rows = self._image_key = None
        super().__init__(parent)

    def _discard_rows(self):
        if self.texture_rows is not None and isValid(self.texture_rows):
            self.texture_rows.deleteLater()
        self.texture_rows = self.row_image = self._device_rows = self._image_key = None

    def graphicsResourcesInvalidated(self):
        self._discard_rows()
        super().graphicsResourcesInvalidated()

    def releaseResources(self):
        super().releaseResources()
        self._discard_rows()

    def _sync_rows(self, cb):
        v = self.parentWidget()
        params = v.waterfall_params()
        if not params:
            return
        hist, columns, bounds = params
        device = self.rhi()
        size = QSize(columns.width, hist.capacity)
        if (self._device_rows is not device or self.texture_rows is None
                or self.texture_rows.pixelSize() != size):
            if self.texture_rows is not None and isValid(self.texture_rows):
                self.texture_rows.deleteLater()
            self._device_rows = device
            self.texture_rows = device.newTexture(QRhiTexture.Format.RGBA8, size)
            if not self.texture_rows.create():
                raise RuntimeError("media.spectrumTexture")
            v.rows.key = None
        changes = v.rows.sync(hist, columns, bounds)
        if not changes:
            return
        batch = device.nextResourceUpdateBatch()
        for start, count in changes:
            part = QRhiTextureSubresourceUploadDescription(v.rows.data[start:start+count].tobytes())
            part.setDestinationTopLeft(QPoint(0, start))
            part.setSourceSize(QSize(size.width(), count))
            part.setDataStride(size.width()*4)
            batch.uploadTexture(self.texture_rows, QRhiTextureUploadDescription(QRhiTextureUploadEntry(0, 0, part)))
            v.rows.uploaded += count
            v.rows.writes += 1
        cb.resourceUpdate(batch)

    def render(self, cb, *args):
        if isinstance(cb, QRhiCommandBuffer):
            try:
                self._sync_rows(cb)
            except Exception as exc:
                self._failed(exc)
                return
        super().render(cb, *args)

    def prePaint(self, painter):
        super().prePaint(painter)
        if self.texture_rows is not None and self._image_key is not self.texture_rows:
            if self.row_image is not None:
                painter.removeImage(self.row_image)
            self.row_image = painter.addImage(self.texture_rows, QCanvasPainter.ImageFlag.Nearest)
            self._image_key = self.texture_rows
