# -*- coding: utf-8 -*-
"""按通道原始频率读取 EDF、EDF+C 和 EDF+D，时间注记保持在原始记录轴上。"""

from dataclasses import dataclass
from fractions import Fraction
import re

import numpy as np

from .models import Channel, SignalBlock, SignalEvent, SignalWindow
from .source import CancelToken, MedicalError

_NS = 1_000_000_000
_ANN = "EDF Annotations"


@dataclass(frozen=True, slots=True)
class EdfHeader:
    """不暴露受试者和记录者标识的通道描述。偏移和长度为字节数。"""

    kind: str
    offset: int
    records: int
    duration: Fraction
    labels: tuple
    counts: tuple
    physical: tuple
    digital: tuple
    units: tuple
    record_bytes: int


def _number(text, *, integer=False):
    if integer:
        if not re.fullmatch(r"[+-]?\d+", text):
            raise MedicalError("edf.number")
        return int(text)
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?\d{1,2})?", text):
        raise MedicalError("edf.number")
    return Fraction(text)


def edf_header(source, *, name=None, cancel=None):
    """核对版本、记录边界和逐通道量程，未知记录数只按完整载荷推导。"""
    head = source.read(name, length=256, cancel=cancel)
    if head[:8] != b"0       ":
        raise MedicalError("edf.version")
    if any(c < 32 or c > 126 for c in head[184:]):
        raise MedicalError("edf.header")
    offset = _number(head[184:192].decode().strip(), integer=True)
    marker = head[192:236].decode().strip()
    if marker.startswith("EDF+") and not marker.startswith(("EDF+C", "EDF+D")):
        raise MedicalError("edf.version")
    kind = marker[:5] if marker.startswith("EDF+") else "EDF"
    records = _number(head[236:244].decode().strip(), integer=True)
    duration = _number(head[244:252].decode().strip())
    n = _number(head[252:256].decode().strip(), integer=True)
    if n < 1 or offset != (n+1)*256 or records < -1 or duration < 0:
        raise MedicalError("edf.header")
    if n > min(4096, source.limits.max_elements) or offset > source.limits.decoded_bytes:
        raise MedicalError("limit")
    header = source.read(name, offset=256, length=offset-256, cancel=cancel)
    if any(c < 32 or c > 126 for c in header):
        raise MedicalError("edf.header")
    pos = 0

    def fields(size):
        nonlocal pos
        lo, pos = pos, pos+n*size
        return tuple(header[i:i+size].decode("ascii").strip() for i in range(lo,pos,size))

    labels = fields(16)
    fields(80)
    units = fields(8)
    physical = tuple((_number(a), _number(b)) for a,b in zip(fields(8),fields(8)))
    digital = tuple((_number(a,integer=True), _number(b,integer=True)) for a,b in zip(fields(8),fields(8)))
    fields(80)
    counts = tuple(_number(x,integer=True) for x in fields(8))
    length = sum(counts)*2
    if min(counts) < 1 or length > 61440 or any(not x for x in labels):
        raise MedicalError("edf.record")
    if (kind != "EDF") != (_ANN in labels):
        raise MedicalError("edf.annotations")
    for label, (lo,hi), (a,b) in zip(labels, physical, digital):
        if lo == hi or not -32768 <= a < b <= 32767:
            raise MedicalError("edf.range")
        if label == _ANN and (a,b) != (-32768,32767):
            raise MedicalError("edf.annotations")
    size = source.size(name)-offset
    if records == -1:
        records = size//length
    if size != records*length or not records:
        raise MedicalError("truncated" if size < records*length or not records else "edf.trailing")
    if records > source.limits.max_elements or size*2 > source.limits.decoded_bytes:
        raise MedicalError("limit")
    if duration and (max(counts)/duration > _NS or duration*records*_NS > 2**63-1-_NS):
        raise MedicalError("edf.clock")
    return EdfHeader(kind, offset, records, duration, labels, counts, physical, digital, units, length)


def _time(text, *, duration=False):
    pattern = rb"\d+(?:\.\d+)?" if duration else rb"[+-]\d+(?:\.\d+)?"
    if len(text)>40 or not re.fullmatch(pattern, text):
        raise MedicalError("edf.time")
    value = Fraction(text.decode("ascii"))
    if abs(value)*_NS > 2**63-1:
        raise MedicalError("edf.time")
    return value


def _tal(raw, first, events, capacity):
    """首通道首个空注记携带时钟。一个 TAL 中可以跟随多个共享持续时间的事件。"""
    clock = None
    position = 0
    while position < len(raw) and raw[position]:
        stop = raw.find(b"\0", position)
        if stop < 0 or raw[stop-1] != 20:
            raise MedicalError("edf.tal")
        parts = raw[position:stop-1].split(b"\x14")
        if len(parts) < 2:
            raise MedicalError("edf.tal")
        time, flag, length = parts[0].partition(b"\x15")
        start = _time(time)
        duration = round(_time(length, duration=True)*_NS) if flag else None
        if not position and first:
            if parts[1] or flag:
                raise MedicalError("edf.clock")
            clock = start
        for text in parts[1:]:
            if not text:
                continue
            if len(events) >= capacity:
                raise MedicalError("limit")
            if any(c < 32 and c not in (9,10,13) for c in text):
                raise MedicalError("edf.tal")
            try:
                label = text.decode("utf8")
            except UnicodeError:
                raise MedicalError("edf.utf8") from None
            events.append(SignalEvent(round(start*_NS), label, duration_ns=duration, code="TAL"))
        position = stop+1
    if any(raw[position:]) or first and clock is None:
        raise MedicalError("edf.clock")
    return clock


def read_edf(source, token, *, name=None, keys=None, cancel=None):
    """按记录实际起点和每路频率生成信号窗口。重名通道需传入一一对应的 keys。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    head = edf_header(source, name=name, cancel=cancel)
    ordinary = [j for j, label in enumerate(head.labels) if label != _ANN]
    if not ordinary or not head.duration:
        raise MedicalError("edf.no_waveform")
    names = tuple(head.labels[j] for j in ordinary) if keys is None else tuple(keys)
    if (len(names)!=len(ordinary) or len(set(names))!=len(names) or
            any(not isinstance(k,str) or not k for k in names)):
        raise MedicalError("edf.channels")
    channels, groups = {}, {}
    for key,j in zip(names, ordinary):
        lo, hi = head.physical[j]
        a, b = head.digital[j]
        scale = (hi-lo)/(b-a)
        unit = head.units[j]
        channels[j] = Channel(key, unit, float(scale) if unit else None, float(a-lo/scale),
                              head.labels[j], head.kind if unit else "")
        groups.setdefault(head.counts[j],[]).append(j)
    rows = []
    offsets = np.cumsum((0,)+head.counts).tolist()
    annotations = [j for j, label in enumerate(head.labels) if label == _ANN]
    events, gaps, runs = [], [], []
    previous = None
    # 按连续段分组，避免把长记录拆成数万份独立的显示对象。
    for i in range(head.records):
        if not i%128:
            cancel.check()
        start = i*head.duration
        for j in annotations:
            raw = source.read(name, offset=head.offset+i*head.record_bytes+offsets[j]*2,
                              length=head.counts[j]*2, cancel=cancel)
            stamp = _tal(raw, j==annotations[0], events, source.limits.max_elements)
            if stamp is not None:
                start = stamp
        if i == 0:
            if not 0 <= start < 1:
                raise MedicalError("edf.clock")
            runs.append((i,start))
        elif start != previous:
            if start < previous or head.kind != "EDF+D":
                raise MedicalError("edf.clock")
            if len(runs)*len(groups) >= source.limits.max_frames:
                raise MedicalError("limit")
            runs.append((i,start))
            gaps.append((round(previous*_NS), round(start*_NS), "gap"))
        previous = start+head.duration
    for segment, (first, start) in enumerate(runs):
        end = runs[segment+1][0] if segment+1<len(runs) else head.records
        length = end-first
        for size, ids in groups.items():
            cancel.check()
            raw = np.empty((size*length,len(ids)), np.int16)
            quality = np.zeros_like(raw, dtype=np.uint16)
            batch = max(1,(4<<20)//head.record_bytes)
            for row in range(0, length, batch):
                count = min(batch, length-row)
                data = source.read(name, offset=head.offset+(first+row)*head.record_bytes,
                                   length=count*head.record_bytes, cancel=cancel)
                records = np.frombuffer(data, dtype="<i2").reshape(count,-1)
                part = slice(row*size,(row+count)*size)
                for column,j in enumerate(ids):
                    stream = records[:,offsets[j]:offsets[j+1]].reshape(-1)
                    low, high = head.digital[j]
                    raw[part,column] = stream
                    quality[part,column] = (stream<low)|(stream>high)
            rows.append(SignalBlock(token, tuple(channels[j] for j in ids), raw, size/head.duration,
                                    first*size, round(start*_NS), quality, segment=str(segment)))
    cancel.check()
    return SignalWindow(tuple(rows), annotations=tuple(events), gaps=tuple(gaps),
                        extent=(round(runs[0][1]*_NS),round(previous*_NS)))
