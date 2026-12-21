# -*- coding: utf-8 -*-
"""比较控件与其空白底图，测量抗锯齿文字、图标的实际墨迹。"""

from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage


def _pixels(image):
    rgba = image.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
    return np.frombuffer(rgba.constBits(), np.uint8).reshape(
        rgba.height(), rgba.width(), 4).astype(np.float32)


def ink_bbox(image, blank, foreground, tag):
    """用前景在背景上的覆盖率定位墨迹，透明底和 RGB 子像素均参与。"""
    assert image.size() == blank.size() and not image.isNull(), tag
    assert foreground.alpha() == 255, tag
    base = _pixels(blank)
    delta = _pixels(image) - base
    contrast = np.array(foreground.getRgb(), dtype=np.float32) - base
    # 同色背景不能提供可见墨迹。沿背景到前景的颜色方向投影，避免
    # 要求抗锯齿像素的红、绿、蓝三个子像素同时命中纯色。
    norm = (contrast * contrast).sum(axis=2)
    coverage = (delta * contrast).sum(axis=2) / np.maximum(norm, 1)
    y, x = np.nonzero(coverage >= 0.5)
    assert len(x) >= 3, f"{tag} 墨迹不足，半覆盖像素 {len(x)}，峰值 {coverage.max():.2f}"
    return int(x.min()), int(x.max()), int(y.min()), int(y.max())


def line_edit_slot_bbox(edit, image, action, foreground, tag):
    """只抹去一个槽位，保留其他图标和文本，测量完整抗锯齿墨迹。"""
    from InstructionX_UIKit.components.line_edit import _transparent_icon

    button = edit._slot_button(action)
    assert button is not None and button.isVisibleTo(edit), tag
    if ((action is edit._suffix_action and edit._suffix_manual)
            or (action is edit._prefix_action and edit._prefix_manual)):
        draw = edit._paint_slot_symbol

        def omit(painter, symbol, target, align_right):
            if target is not button:
                draw(painter, symbol, target, align_right)

        with patch.object(edit, "_paint_slot_symbol", side_effect=omit):
            blank = edit.grab().toImage()
    else:
        icon = action.icon()
        try:
            action.setIcon(_transparent_icon(button.iconSize().width(), edit.devicePixelRatioF()))
            blank = edit.grab().toImage()
        finally:
            action.setIcon(icon)
    return ink_bbox(image, blank, foreground, tag)
