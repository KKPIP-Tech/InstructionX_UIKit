# -*- coding: utf-8 -*-
"""波形复用组独立读取。通道定标保留在每个 Channel 上。"""

from fractions import Fraction
import numpy as np

from ..models import Channel, SignalBlock, SignalWindow
from ..source import MedicalError
from .dataset import Dataset, read_dicom

_TYPES = {"SB": "i1", "UB": "u1", "SS": "<i2", "US": "<u2", "SL": "<i4", "UL": "<u4"}


def _channel(entry, index, names):
    label = entry.value(0x003A0203, "")
    codes = entry.items(0x003A0208)
    code = codes[0].value(0x00080100, "") if len(codes) == 1 else ""
    key = names.get(index, label or code or str(index+1))
    units = entry.items(0x003A0211)
    unit = units[0].value(0x00080100, "") if len(units) == 1 else ""
    magnitude = entry.number(0x003A0210)
    correction = entry.number(0x003A0212)
    baseline = entry.number(0x003A0213)
    if not unit or not magnitude or not correction or baseline is None:
        return Channel(key, label=label)
    scale = magnitude * correction
    return Channel(key, unit, scale, -baseline/scale, label, "DICOM")


def read_dicom_waveform(source, token, *, group=0, names=None, cancel=None):
    """按零基复用组和列索引读取。非零时间偏移以独立块保留，拒绝歧义布局。"""
    doc = source if isinstance(source, Dataset) else read_dicom(source, cancel=cancel)
    groups = doc.items(0x54000100)
    if not 0 <= group < len(groups):
        raise MedicalError("wave.group")
    g = groups[group]
    n = g.number(0x003A0010, integer=True)
    count = g.number(0x003A0005, integer=True)
    definitions = g.items(0x003A0200)
    rate = g.number(0x003A001A)
    if not rate or not 0 < rate <= 1_000_000_000 or not n or not count or len(definitions) != count:
        raise MedicalError("wave.layout")
    rate = Fraction(str(rate))
    dtype = _TYPES.get(g.value(0x54001006))
    bits = g.number(0x54001004, integer=True)
    if not dtype or bits != np.dtype(dtype).itemsize * 8:
        raise MedicalError("wave.encoding")
    size = doc.source.limits.product(n, count, itemsize=bits//8)
    element = g.elements.get(0x54001010)
    if element is None or element.length != size + size%2:
        raise MedicalError("truncated")
    raw = np.frombuffer(g.bytes(0x54001010, cancel=cancel), dtype=dtype, count=n*count).reshape(n, count)
    quality = np.zeros(raw.shape, np.uint16)
    if 0x5400100A in g.elements:
        padding = g.bytes(0x5400100A)
        if len(padding) != max(2, bits//8):
            raise MedicalError("wave.padding")
        quality[raw == np.frombuffer(padding, dtype=dtype, count=1)[0]] = 1
    start = round(g.number(0x00181068, 0.) * 1_000_000)
    channels, offsets = [], {}
    for i, definition in enumerate(definitions):
        stored = definition.number(0x003A021A, integer=True)
        if stored is None or not 1 <= stored <= bits:
            raise MedicalError("wave.bits")
        if stored != bits:
            valid = raw[quality[:, i] == 0, i]
            sign = int(raw.dtype.kind == "i")
            limit = 1 << (stored-sign)
            if len(valid) and (int(valid.min()) < -sign*limit or int(valid.max()) >= limit):
                raise MedicalError("wave.bits")
        channels.append(_channel(definition, i, names or {}))
        skew = definition.number(0x003A0214)
        samples = definition.number(0x003A0215)
        if samples is not None:
            delta = float(Fraction(str(samples))/rate)
            if skew is not None and abs(skew-delta) > 1.e-9:
                raise MedicalError("wave.skew")
            skew = delta
        offset = start + round(((skew or 0.) + definition.number(0x003A0218, 0.))*1_000_000_000)
        offsets.setdefault(offset, []).append(i)
        status = definition.value(0x003A0205, "OK")
        states = (status,) if isinstance(status, str) else status
        if any(s in ("INVALID", "DISCONNECTED", "QUESTIONABLE", "UNCALIBRATED") for s in states):
            quality[:, i] |= 2
    if len({c.key for c in channels}) != count:
        raise MedicalError("wave.duplicate")
    if cancel is not None:
        cancel.check()
    return SignalWindow(tuple(SignalBlock(token, tuple(channels[i] for i in indices), raw[:, indices],
                                          rate, first_ns=stamp, quality=quality[:, indices], segment=str(group))
                              for stamp, indices in offsets.items()))
