# -*- coding: utf-8 -*-
"""缩略图由独立画笔持有。淘汰或切源时在下次绘制前释放。"""

from PySide6.QtCanvasPainter import QCanvasPainter
from .canvas import CanvasSurface


class FilmSurface(CanvasSurface):
    _own_label_cache = True

    def __init__(self, owner):
        super().__init__(owner)
        self.setSharedPainter(False)
        self._handles = {}

    def graphicsResourcesInvalidated(self):
        self._handles.clear()
        super().graphicsResourcesInvalidated()

    def paint(self, ctx):
        retained = self.parentWidget()._retained
        for key in self._handles.keys()-retained:
            ctx.removeImage(self._handles.pop(key))
        super().paint(ctx)

    def draw_thumb(self, painter, key, image, rect):
        painter.flush()
        item = self._handles.get(key)
        if item is None:
            item = painter.ctx.addImage(image, QCanvasPainter.ImageFlag.Premultiplied)
            if item.isNull():
                raise RuntimeError("timeline.thumbnail")
            self._handles[key] = item
        painter.ctx.drawImage(item, rect)
