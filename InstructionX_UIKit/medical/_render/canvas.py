# -*- coding: utf-8 -*-
"""直接绘制到 Qt 自动选择的画布，复用仓库的字形与线段批绘。"""

from PySide6.QtCanvasPainter import QCanvasPainterWidget
from PySide6.QtCore import Signal

from ..._instruments.panel_canvas import _DialPainter


class CanvasSurface(QCanvasPainterWidget):
    failed = Signal(str)

    def __init__(self, owner):
        super().__init__(owner)
        self.painted = None
        self._failed = False
        self.renderFailed.connect(self._fail)
        self.setSharedPainter(True)

    def _fail(self):
        if not self._failed:
            self._failed = True
            self.failed.emit("canvas.failed")

    def graphicsResourcesInvalidated(self):
        super().graphicsResourcesInvalidated()
        self.painted = None
        if (owner := self.parentWidget()) is not None and owner._surface is self:
            owner._generation += 1

    def paint(self, ctx):
        if self._failed:
            return
        owner = self.parentWidget()
        self.painted = None
        p = None
        ctx.save()
        try:
            p = _DialPainter(self, ctx)
            version = owner._version
            owner._paint(p)
            p.flush()
            self.painted = version
        except Exception:
            self._fail()
        finally:
            if p is not None:
                for _ in p.stack:
                    ctx.restore()
            ctx.restore()
