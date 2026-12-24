# -*- coding: utf-8 -*-
"""图表的共享 Canvas 标签与常规文字分流。"""

from .._canvas_labels import CanvasLabelCache

__all__ = ["CanvasLabelCache", "paint_label"]


def paint_label(painter, text, rect, font, color, align, baseline):
    """保留原生数字与普通文字路径，避免共享画笔丢失后加入的中文字形。"""
    if not text.isascii():
        cache = getattr(painter, "_uikit_labels", None)
        if cache is not None and cache.draw(text, rect, font, color, align, baseline):
            return
    painter.setFillStyle(color)
    painter.setFont(font)
    painter.setTextAlign(align)
    painter.setTextBaseline(baseline)
    painter.fillText(text, rect)
