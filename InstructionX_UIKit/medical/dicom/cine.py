# -*- coding: utf-8 -*-
"""多帧影像的独立时基和超声区域。未提供采集时基时只返回原帧号。"""

from decimal import Decimal, InvalidOperation
from itertools import accumulate

from .._frame_track import FramePoint
from ..models import DocumentRef
from ..source import MedicalError


def _ns(value):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or abs(n) > 9_000_000_000_000:
            return None
        return round(n*1_000_000)
    except (InvalidOperation, ValueError, OverflowError):
        return None


def timing(doc, count):
    """只接受帧增量指针明确指向的时基，矛盾或缺少时退回序号。"""
    if count <= 1:
        return ()
    try:
        pointer = doc.value(0x00280009)
        offset = _ns(doc.value(0x00181066, 0))
        if offset is None:
            return ()
        if pointer == 0x00181063:
            step = _ns(doc.value(pointer))
            if step and step > 0 and offset+(count-1)*step < 1 << 63:
                return tuple((offset+i*step, step) for i in range(count))
        elif pointer == 0x00181065:
            seq = doc.value(pointer)
            if not isinstance(seq, tuple) or len(seq) != count:
                return ()
            increments = tuple(_ns(v) for v in seq)
            if increments[0] != 0 or any(not v or v < 0 for v in increments[1:]):
                return ()
            times = tuple(offset+t for t in accumulate(increments))
            if times[-1] < 1 << 63:
                return tuple(zip(times, (*increments[1:], None)))
    except MedicalError as error:
        if error.code not in ("dicom.charset", "dicom.binary", "dicom.length"):
            raise
    return ()


def cine_points(doc, token, *, revision=0):
    """返回可直接交给 FrameNavigator 的一基源帧索引，不解码像素。"""
    size = doc.number(0x00280008, 1, integer=True)
    key = doc.value(0x00080018)
    if not key or not 1 <= size <= doc.source.limits.max_frames:
        raise MedicalError("dicom.frame")
    times = timing(doc, size)
    return tuple(FramePoint(DocumentRef(token, key, revision, "DICOM", fields=(i+1,)), i+1,
                            *(times[i] if times else (None, None))) for i in range(size))


def regions(doc, w, h):
    """只在二维空间格式且两轴都是厘米时生成毫米尺度，保留无效区用于交叠判断。"""
    zones = []
    for i, item in enumerate(doc.items(0x00186011)):
        if i >= 4096:
            raise MedicalError("limit")
        bounds = tuple(item.number(t, integer=True) for t in (0x00186018, 0x0018601A, 0x0018601C, 0x0018601E))
        if (None in bounds or not 0 <= bounds[0] <= bounds[2] < w or
                not 0 <= bounds[1] <= bounds[3] < h):
            raise MedicalError("dicom.region")
        units = (item.number(0x00186024), item.number(0x00186026))
        scale = (item.number(0x0018602C), item.number(0x0018602E))
        valid = (item.number(0x00186012) == 1 and units == (3, 3)
                 and all(v and abs(v) < 1.e10 for v in scale))
        zones.append(dict(key=i+1, bounds=bounds, units=units, delta=scale,
                          mm=tuple(v*10 for v in scale) if valid else None))
    return tuple(zones)
