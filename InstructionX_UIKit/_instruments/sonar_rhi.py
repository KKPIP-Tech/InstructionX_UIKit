# -*- coding: utf-8 -*-
"""原始声呐矩阵及不等距行列索引。多个舷侧按同一时间轴绘制，斜纹各自起算。"""

from math import ceil
from struct import pack

from PySide6.QtGui import QImage, QRhi

from .drawing import ink
from .echo_rhi import EchoSurface, _Resources


def _lookup(sections, width):
    """一个纹素同时保存两个小端无符号索引。65535 单独表示覆盖外。"""
    import numpy as np
    image = QImage(width, 1, QImage.Format_RGBA8888)
    if image.isNull():
        raise RuntimeError("声呐索引图像分配失败")
    table = np.frombuffer(image.bits(), dtype="<u2").reshape(width, 2)
    table.fill(65535)
    table[:len(sections[0].rows), 1] = sections[0].rows
    first = 0
    offset = 0
    for section in sections:
        stop = first+len(section.columns)
        columns = section.columns
        if offset:
            columns = np.where(columns < 0, -1, columns+offset)
        table[first:stop, 0] = columns
        first = stop
        offset += section.levels.shape[1]
    return image


class _Sections(_Resources):
    """只保留当前设备的一次上传。窄窗只画所选舷侧，切换时必须重传。"""

    fragment = "sonar"
    _parts = ()

    def prepare(self, device, target, layer, ratio, enabled):
        import numpy as np
        scan, sections = layer
        primary = sections[0]
        rows = primary.levels.shape[0]
        cols = sum(s.levels.shape[1] for s in sections)
        length = max(len(primary.rows), sum(len(s.columns) for s in sections))
        limit = device.resourceLimit(QRhi.ResourceLimit.TextureSizeMax)
        if max(rows, cols) > min(65535, limit) or length > limit:
            raise RuntimeError("声呐网格超过当前设备限制")
        parts = tuple(id(s.levels) for s in sections)
        if parts != self._parts:
            self.uploaded = None
            self._parts = parts
        if len(sections) == 2:
            second = sections[1]
            if not np.array_equal(primary.rows, second.rows):
                raise RuntimeError("左右舷时间索引不一致")
            cells = np.concatenate((primary.levels, second.levels), axis=1)
            extra = second.rect.getRect()
        else:
            cells = primary.levels
            extra = (0, 0, 0, 0)
        colors = ("bg.base", "bg.muted", *primary.palette, "instrument.uncovered", "bg.base")
        params = pack("=56f", *target.pixelSize().toTuple(), 1 if device.isYUpInNDC() else -1,
                      1. if enabled else .6, *primary.rect.getRect(), *extra,
                      length, len(primary.columns), 0, 0, cols, rows,
                      max(1, round(8*ratio)), ceil(1.6*ratio),
                      *(v for role in colors for v in ink(role).getRgbF()))
        return self._upload(device, target, scan, cells, _lookup(sections, length), params)


class SonarSurface(EchoSurface):
    """同一设备视口支持时深、前视和侧扫。"""

    _resources = _Sections
