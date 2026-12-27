# -*- coding: utf-8 -*-
"""Canvas 场景只缓存渐变参数，每次填充使用独立的原生画刷。"""

from dataclasses import dataclass

from PySide6.QtCanvasPainter import QCanvasLinearGradient
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor


@dataclass(frozen=True, slots=True)
class LinearGradient:
    """等距色标按起点到终点排列，避免跨帧持有已交给画家的渐变。"""

    start: QPointF
    end: QPointF
    colors: tuple[QColor, ...]

    def build(self) -> QCanvasLinearGradient:
        gradient = QCanvasLinearGradient(self.start, self.end)
        last = len(self.colors) - 1
        for index, color in enumerate(self.colors):
            gradient.setColorAt(index / last if last else 0.0, color)
        return gradient
