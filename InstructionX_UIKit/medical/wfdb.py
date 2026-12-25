# -*- coding: utf-8 -*-
"""WFDB 定频、固定布局分段与 MIT 注记。关联文件限同一授权资源集合。"""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite
import re
from struct import unpack_from

import numpy as np

from .models import Channel, SignalBlock, SignalWindow
from .source import CancelToken, MedicalError, SourceSet

_NS = 1_000_000_000


@dataclass(frozen=True, slots=True)
class WfdbHeader:
    """可独立检查的头字段。未支持的信号布局不影响头部浏览。"""

    name: str
    count: int
    rate: Fraction
    samples: int
    segments: int
    rows: tuple


def wfdb_header(source: SourceSet, *, name=None, cancel=None):
    """读取有限头部。未明确指定时基与样本数时拒绝定量。"""
    if source.size(name) > min(1 << 20, source.limits.decoded_bytes):
        raise MedicalError("limit")
    try:
        lines = source.read(name, cancel=cancel).decode("ascii").splitlines()
        rows = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
        head = rows[0].split()
        key, _, parts = head[0].partition("/")
        n, count, rate, samples = int(parts or 0), int(head[1]), Fraction(head[2].split("/")[0]), int(head[3])
        if (not key or min(count, samples) <= 0 or n < 0 or not 0 < rate <= _NS
                or len(rows)-1 != (n or count) or n > source.limits.max_files):
            raise MedicalError("wfdb.header")
        source.limits.product(count, samples, itemsize=4)
        return WfdbHeader(key, count, rate, samples, n, tuple(rows[1:]))
    except MedicalError:
        raise
    except (IndexError, UnicodeError, ValueError, ZeroDivisionError):
        raise MedicalError("wfdb.header") from None


def _layout(row, index):
    parts = row.split(maxsplit=8)
    if len(parts) < 2:
        raise MedicalError("wfdb.header")
    fmt = re.fullmatch(r"(\d+)(?:x(\d+))?(?::(\d+))?(?:\+(\d+))?", parts[1])
    if not fmt or fmt[1] not in ("16", "212") or int(fmt[2] or 1) != 1 or int(fmt[3] or 0):
        raise MedicalError("wfdb.encoding")
    try:
        info = parts[2] if len(parts) > 2 else "0"
        info = re.fullmatch(r"([^(/]+)(?:\(([-+]?\d+)\))?(?:/(.+))?", info)
        if not info:
            raise MedicalError("wfdb.gain")
        gain = float(info[1])
        if not isfinite(gain):
            raise MedicalError("wfdb.gain")
        baseline = int(info[2] or (parts[4] if len(parts) > 4 else 0))
        unit = info[3] or ""
        key = parts[8] if len(parts) == 9 else str(index+1)
        channel = Channel(key, unit, 1./gain if gain and unit else None, baseline,
                          calibration="WFDB" if gain and unit else "")
        first = int(parts[5]) if len(parts) > 5 else None
        checksum = int(parts[6]) if len(parts) > 6 else None
        return parts[0], fmt[1], int(fmt[4] or 0), channel, first, checksum
    except MedicalError:
        raise
    except (ValueError, OverflowError):
        raise MedicalError("wfdb.header") from None


def _values(source, key, fmt, offset, size, cancel):
    length = 2*size if fmt == "16" else (3*size+1)//2
    if source.size(key) < offset+length:
        raise MedicalError("truncated")
    blob = source.read(key, offset=offset, length=length, cancel=cancel)
    if fmt == "16":
        return np.frombuffer(blob, "<i2")
    groups = np.frombuffer(blob + (b"\0" if size%2 else b""), np.uint8).reshape(-1, 3).astype(np.int16)
    result = np.empty(2*len(groups), np.int16)
    result[::2] = groups[:, 0] | (groups[:, 1] & 15) << 8
    result[1::2] = groups[:, 2] | (groups[:, 1] & 240) << 4
    return ((result[:size] ^ 2048) - 2048).astype(np.int16, copy=False)


def _block(source, name, header, token, cancel, start=0):
    groups = {}
    channels, specs = [], []
    for index, row in enumerate(header.rows):
        file, fmt, offset, channel, first, checksum = _layout(row, index)
        groups.setdefault(file, []).append(index)
        channels.append(channel)
        specs.append((fmt, offset, first, checksum))
    if len(set(c.key for c in channels)) != len(channels):
        raise MedicalError("wfdb.ambiguous_channel")
    raw = np.empty((header.samples, header.count), np.int16)
    quality = np.zeros(raw.shape, np.uint16)
    for file, ids in groups.items():
        cancel.check()
        fmt, offset = specs[ids[0]][:2]
        if any(specs[i][:2] != (fmt, offset) for i in ids):
            raise MedicalError("wfdb.layout")
        key = source.related(file, relative_to=name)
        values = _values(source, key, fmt, offset, header.samples*len(ids), cancel)
        raw[:, ids] = values.reshape(header.samples, len(ids))
        quality[:, ids] = raw[:, ids] == (-32768 if fmt == "16" else -2048)
    for i, (_, _, first, checksum) in enumerate(specs):
        if first is not None and raw[0, i] != first:
            raise MedicalError("wfdb.initial")
        if checksum is not None and int(raw[:, i].sum(dtype=np.int64)) % 65536 != checksum % 65536:
            raise MedicalError("wfdb.checksum")
    return SignalBlock(token, tuple(channels), raw, header.rate, start, round(start*_NS/header.rate),
                       quality, segment=header.name)


def wfdb_events(data, rate, *, labels=None, max_events=1_000_000):
    """按 MIT 编码定位事件。附加文本不自动转为画面标签，标签映射由宿主提供。"""
    if rate <= 0 or len(data)%2:
        raise MedicalError("wfdb.annotation")
    events = []
    offset = seq = 0
    while offset+2 <= len(data):
        value, = unpack_from("<H", data, offset)
        offset += 2
        kind, delta = divmod(value, 1024)
        if not value:
            return tuple(events)
        if kind == 59:
            if delta or offset+4 > len(data):
                raise MedicalError("truncated")
            high, low = unpack_from("<hH", data, offset)
            seq += (high << 16) + low
            offset += 4
        elif kind == 63:
            offset += delta + delta%2
            if offset > len(data):
                raise MedicalError("truncated")
        elif kind in (60, 61, 62):
            if not events:
                raise MedicalError("wfdb.annotation")
        elif 0 < kind <= 49:
            seq += delta
            if len(events) >= max_events:
                raise MedicalError("limit")
            events.append((round(seq*_NS/rate), str((labels or {}).get(kind, kind))))
        else:
            raise MedicalError("wfdb.annotation")
    raise MedicalError("truncated")


def read_wfdb(source: SourceSet, token, *, header=None, annotations=None, labels=None, cancel=None):
    """定频 16、212 和固定布局分段。空段保留时间；列布局不一致时拒绝拼接。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    name = header or source.primary
    head = wfdb_header(source, name=name, cancel=cancel)
    blocks = []
    if not head.segments:
        blocks.append(_block(source, name, head, token, cancel))
    else:
        start = 0
        for row in head.rows:
            cancel.check()
            parts = row.split()
            if len(parts) != 2 or not parts[1].isdigit() or not 0 < int(parts[1]) <= head.samples-start:
                raise MedicalError("wfdb.segment")
            length = int(parts[1])
            if parts[0] != "~":
                key = source.related(parts[0] + ".hea", relative_to=name)
                sub = wfdb_header(source, name=key, cancel=cancel)
                if sub.segments or (sub.count, sub.rate, sub.samples) != (head.count, head.rate, length):
                    raise MedicalError("wfdb.segment")
                block = _block(source, key, sub, token, cancel, start)
                if blocks and [c.key for c in block.channels] != [c.key for c in blocks[0].channels]:
                    raise MedicalError("wfdb.layout")
                blocks.append(block)
            start += length
        if start != head.samples or not blocks:
            raise MedicalError("wfdb.segment")
    events = ()
    if annotations is not None:
        key = source.related(annotations, relative_to=name)
        events = wfdb_events(source.read(key, cancel=cancel), head.rate, labels=labels,
                             max_events=source.limits.max_elements)
    cancel.check()
    return SignalWindow(tuple(blocks), events)
