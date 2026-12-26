# -*- coding: utf-8 -*-
"""单帧标量窗变换与缩略图。无效像素透明，不回写原数据。"""

from math import isfinite

import numpy as np
from PySide6.QtGui import QImage


def default_window(frame):
    if frame.window is not None:
        return frame.window
    a = frame.pixels
    valid = np.isfinite(a)
    if frame.valid is not None:
        valid &= frame.valid
    if not valid.any():
        return 0., 1.
    valid_values = a[valid]
    low, high = sorted((float(x)*frame.slope+frame.intercept for x in
                        (valid_values.min(), valid_values.max())))
    return (low+high+1.)*.5, max(1., high-low+1.)


def plane_window(center, width):
    """LINEAR 的半级偏移。单级窗使用阈值。"""
    if not isfinite(center) or not isfinite(width) or width < 1:
        raise ValueError("image.window")
    return center-.5, width-1.


def as_image(values):
    values = np.ascontiguousarray(values, dtype=np.uint8)
    fmt = (QImage.Format_Grayscale8 if values.ndim == 2 else QImage.Format_RGBA8888
           if values.shape[2] == 4 else QImage.Format_RGB888)
    rows, cols = values.shape[:2]
    return QImage(values.data, cols, rows, values.strides[0], fmt).copy()


def frame_image(frame, *, window=None, invert=False):
    """从原始帧生成独立的可显示 QImage。窗参数按中心、宽度排列。"""
    a = frame.pixels
    if a.ndim == 3:
        if a.dtype != np.uint8:
            raise ValueError("image.color")
        result = a
        if invert:
            result = a.copy()
            result[..., :3] = 255-a[..., :3]
        valid = frame.valid
    else:
        center, span = plane_window(*(default_window(frame) if window is None else window))
        values = a.astype(float)*frame.slope + frame.intercept
        valid = np.isfinite(values)
        if frame.valid is not None:
            valid &= frame.valid
        values[~valid] = center
        if span:
            result = np.clip((values-center)/span+.5, 0, 1)
        else:
            result = (values > center).astype(float)
        if invert != (frame.photometric == "MONOCHROME1"):
            result = 1.-result
        result = np.rint(result*255).astype(np.uint8)
    if valid is None or valid.all():
        return as_image(result)
    rgba = np.empty(a.shape[:2]+(4,), np.uint8)
    rgba[..., :3] = result[..., None] if result.ndim == 2 else result[..., :3]
    rgba[..., 3] = np.where(valid, result[..., 3] if a.ndim == 3 and a.shape[2] == 4 else 255, 0)
    return as_image(rgba)
