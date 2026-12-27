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


class _Rows:
    """独立于 QWidget 生命周期回收外部纹理，不跨窗口保留画笔句柄。"""

    def __init__(self):
        self.texture = self.device = self.image = self.key = None

    def discard(self):
        if self.texture is not None and isValid(self.texture):
            self.texture.deleteLater()
        self.texture = self.device = self.image = self.key = None


class WaterfallCanvas(_Canvas):
    """在 Qt 打开绘制通道前更新纹理，Canvas 负责其余图元和文字。"""

    def __init__(self, parent):
        self._rows = _Rows()
        super().__init__(parent)
        self.destroyed.connect(self._rows.discard)

    @property
    def row_image(self):
        return self._rows.image

    def graphicsResourcesInvalidated(self):
        self._rows.discard()
        super().graphicsResourcesInvalidated()

    def releaseResources(self):
        super().releaseResources()
        self._rows.discard()

    def _sync_rows(self, cb):
        v = self.parentWidget()
        params = v.waterfall_params()
        if not params:
            return
        hist, columns, bounds = params
        device = self.rhi()
        size = QSize(columns.width, hist.capacity)
        rows = self._rows
        if rows.device is not device or rows.texture is None or rows.texture.pixelSize() != size:
            if rows.device is not device:
                rows.discard()
            elif rows.texture is not None and isValid(rows.texture):
                rows.texture.deleteLater()
                rows.key = None
            rows.device = device
            rows.texture = device.newTexture(QRhiTexture.Format.RGBA8, size)
            if not rows.texture.create():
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
            batch.uploadTexture(rows.texture, QRhiTextureUploadDescription(QRhiTextureUploadEntry(0, 0, part)))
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
        rows = self._rows
        if rows.texture is not None and rows.key is not rows.texture:
            if rows.image is not None:
                painter.removeImage(rows.image)
            rows.image = painter.addImage(rows.texture, QCanvasPainter.ImageFlag.Nearest)
            rows.key = rows.texture
