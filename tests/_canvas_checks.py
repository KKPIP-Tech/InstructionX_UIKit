# -*- coding: utf-8 -*-
"""核对原生窗口客户区中的图线、引脚文字及实际物理尺寸。"""

import numpy as np
from PySide6.QtGui import QImage


def window_pixels(image, size):
    if image.isNull() or image.size() != size:
        raise AssertionError(f"客户区截图尺寸 {image.size().toTuple()}，期望 {size.toTuple()}")
    rgba = image.convertToFormat(QImage.Format_RGBA8888)
    # 返回独立的 RGB 数组。以有符号数比较颜色，避免暗色比亮色减法下溢。
    pixels = np.frombuffer(rgba.constBits(), np.uint8).reshape(rgba.height(), rgba.width(), 4)
    if not np.all(pixels[:, :, 3]):
        raise AssertionError("主窗口客户区含完全透明的像素")
    if np.all(pixels[:, :, :3] == pixels[0, 0, :3]):
        raise AssertionError("主窗口客户区为纯色")
    return pixels[:, :, :3].astype(np.int16)


def pin_ink(pixels, rect, span, background, foreground):
    """要求标签区同时出现纸面与字迹。整体偏色、空白和两枚噪点都不算文字。"""
    left, top, right, bottom = rect
    if not (0 <= left < right <= pixels.shape[1] and 0 <= top < bottom <= pixels.shape[0]):
        raise AssertionError(f"引脚标签范围超出截图 {rect}")
    patch = pixels[top:bottom, left:right]
    delta = np.max(np.abs(patch - background), axis=2)
    ink = delta > 50
    columns = np.flatnonzero(ink.any(axis=0))
    if span <= 0 or not len(columns) or columns[-1] - columns[0] + 1 < .7 * span:
        raise AssertionError(f"文字覆盖列不足 {len(columns)} 列，预期字宽 {span:.2f}")
    if (np.count_nonzero(delta <= 10) < delta.size * .25 or
            np.count_nonzero(ink.any(axis=1)) < 3 or
            np.count_nonzero(np.max(np.abs(patch - foreground), axis=2) <= 48) < 3):
        raise AssertionError("未发现引脚文字与背景的有效对比")


def line_ink(pixels, rect, colors):
    """只检查绘图区内的实际系列颜色。图例、坐标刻度和控件外框不能充当图线。"""
    left, top, right, bottom = rect
    if not (0 <= left < right <= pixels.shape[1] and 0 <= top < bottom <= pixels.shape[0]):
        raise AssertionError(f"绘图区超出截图 {rect}")
    if len(colors) != 2 or colors[0] == colors[1]:
        raise AssertionError(f"折线图应有两种颜色的系列，实际为 {colors}")
    patch = pixels[top:bottom, left:right]
    for color in colors:
        mask = np.max(np.abs(patch - color), axis=2) <= 20
        columns = np.count_nonzero(mask.any(axis=0))
        rows = np.count_nonzero(mask.any(axis=1))
        if columns < patch.shape[1] * .20 or rows < 6 or np.count_nonzero(mask) > mask.size * .12:
            raise AssertionError(f"绘图区未见颜色 {color} 的曲线，覆盖 {columns} 列和 {rows} 行")
