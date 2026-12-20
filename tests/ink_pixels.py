# -*- coding: utf-8 -*-
"""比较控件与其空白底图，测量抗锯齿文字、图标的实际墨迹。"""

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
