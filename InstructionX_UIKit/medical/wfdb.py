# -*- coding: utf-8 -*-
"""WFDB 多频、分段和打包布局与 MIT 注记。关联文件限同一授权资源集合。"""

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
    return _header(source, name, cancel)


def _header(source, name, cancel, *, template=False):
    if source.size(name) > min(1 << 20, source.limits.decoded_bytes):
        raise MedicalError("limit")
    try:
        lines = source.read(name, cancel=cancel).decode("ascii").splitlines()
        rows = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
        head = rows[0].split()
        key, _, parts = head[0].partition("/")
        n, count, rate, samples = int(parts or 0), int(head[1]), Fraction(head[2].split("/")[0]), int(head[3])
        if (not key or count < 1 or samples < int(not template) or n < 0 or not 0 < rate <= _NS
                or len(rows)-1 != (n or count) or n > source.limits.max_files):
            raise MedicalError("wfdb.header")
        source.limits.product(count, max(samples, 1), itemsize=4)
        return WfdbHeader(key, count, rate, samples, n, tuple(rows[1:]))
    except MedicalError:
        raise
    except (IndexError, UnicodeError, ValueError, ZeroDivisionError):
        raise MedicalError("wfdb.header") from None


_INVALID = {"16": -32768, "61": -32768, "160": -32768, "80": -128, "24": -(1<<23),
            "32": -(1<<31), "212": -2048, "310": -512, "311": -512}


def _layout(row, index, *, template=False):
    parts = row.split(maxsplit=8)
    if len(parts) < 2:
        raise MedicalError("wfdb.header")
    fmt = re.fullmatch(r"(\d+)(?:x(\d+))?(?::(\d+))?(?:\+(\d+))?", parts[1])
    if not fmt or not (fmt[1] in _INVALID or template and fmt[1] == "0"):
        raise MedicalError("wfdb.encoding")
    try:
        multiple, skew, offset = (int(fmt[n] or default) for n, default in ((2, 1), (3, 0), (4, 0)))
        if not 1 <= multiple <= 65536 or template and (parts[0] != "~" or len(parts) != 9):
            raise MedicalError("wfdb.layout")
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
        return parts[0], fmt[1], offset, channel, first, checksum, multiple, skew
    except MedicalError:
        raise
    except (ValueError, OverflowError):
        raise MedicalError("wfdb.header") from None


def _values(source, key, fmt, offset, size, cancel):
    """按信号文件中交织的原始样本数取值，末尾不足整组时只取真实样本。"""
    direct = {"16":"<i2", "61":">i2", "80":"u1", "160":"<u2", "32":"<i4"}
    if fmt in direct:
        dtype = np.dtype(direct[fmt])
        length = size*dtype.itemsize
    elif fmt == "24":
        length = size*3
    elif fmt == "212":
        length = (size*3+1)//2
    else:
        n, last = divmod(size, 3)
        length = n*4 + (0 if last == 0 else 2 if last == 1 else 4 if fmt == "310" else 3)
    if source.size(key) < offset+length:
        raise MedicalError("truncated")
    blob = source.read(key, offset=offset, length=length, cancel=cancel)
    if fmt in direct:
        array = np.frombuffer(blob, dtype)
        if fmt in ("80", "160"):
            return array.astype(np.int32)+_INVALID[fmt]
        return array
    if fmt == "24":
        a = np.frombuffer(blob, np.uint8).reshape(-1,3)
        codes = a[:, 0].astype(np.int32) | a[:, 1].astype(np.int32) << 8 | a[:, 2].astype(np.int32) << 16
        return (codes ^ (1<<23)) - (1<<23)
    if fmt == "212":
        g = np.frombuffer(blob + (b"\0" if size%2 else b""), np.uint8).reshape(-1, 3).astype(np.int16)
        result = np.empty(2*len(g), np.int16)
        result[::2] = g[:, 0] | (g[:, 1] & 15) << 8
        result[1::2] = g[:, 2] | (g[:, 1] & 240) << 4
        return (result[:size] ^ 2048) - 2048
    a = np.frombuffer(blob + bytes(-length%4), "<u4")
    result = np.empty(len(a)*3, np.int16)
    if fmt == "310":
        result[::3] = a >> 1 & 1023
        result[1::3] = a >> 17 & 1023
        result[2::3] = (a >> 11 & 31) | (a >> 27) << 5
    else:
        for i in range(3):
            result[i::3] = a >> (10*i) & 1023
    return (result[:size] ^ 512) - 512


def _blocks(source, name, header, token, cancel, start=0, *, layout=None, room=None):
    groups, planes = {}, {}
    specs = [_layout(row, i) for i, row in enumerate(header.rows)]
    channels = tuple(spec[3].key for spec in specs)
    if len(set(channels)) != len(specs):
        raise MedicalError("wfdb.ambiguous_channel")
    if layout is not None:
        if any(len(row.split(maxsplit=8)) != 9 for row in header.rows):
            raise MedicalError("wfdb.layout")
        for spec in specs:
            ch = spec[3]
            if ch.key not in layout or (ch.unit, spec[6]) != layout[ch.key]:
                raise MedicalError("wfdb.layout")
    sizes = 0
    for i, (file, fmt, offset, channel, first, checksum, multiple, skew) in enumerate(specs):
        groups.setdefault(file, []).append(i)
        if header.rate*multiple > _NS or skew >= header.samples*multiple:
            raise MedicalError("wfdb.layout")
        wide = fmt in ("24", "32")
        sizes += header.samples*multiple*(6 if wide else 4)
        planes.setdefault((multiple, skew, wide), []).append(i)
    if sizes > (source.limits.decoded_bytes if room is None else room):
        raise MedicalError("limit")
    vectors = {}
    for file, ids in groups.items():
        cancel.check()
        fmt, offset = specs[ids[0]][1:3]
        if any(specs[i][1:3] != (fmt, offset) for i in ids):
            raise MedicalError("wfdb.layout")
        key = source.related(file, relative_to=name)
        count = sum(specs[i][6] for i in ids)
        values = _values(source, key, fmt, offset, header.samples*count, cancel).reshape(header.samples, count)
        col = 0
        for i in ids:
            _, _, _, _, first, checksum, multiple, skew = specs[i]
            vector = values[:, col:col+multiple].reshape(-1)
            col += multiple
            if first is not None and int(vector[0]) != first:
                raise MedicalError("wfdb.initial")
            if checksum is not None and int(vector.sum(dtype=np.int64)) % 65536 != checksum % 65536:
                raise MedicalError("wfdb.checksum")
            vectors[i] = vector[skew:]
    output = []
    for (multiple, skew, wide), ids in planes.items():
        cancel.check()
        if layout is not None:
            order = {k:j for j,k in enumerate(layout)}
            ids.sort(key=lambda i: order[channels[i]])
        raw = np.column_stack([vectors[i] for i in ids]).astype(np.int32 if wide else np.int16, copy=False)
        quality = raw == np.array([_INVALID[specs[i][1]] for i in ids])
        output.append(SignalBlock(token, tuple(specs[i][3] for i in ids), raw, header.rate*multiple,
                                  start*multiple, round(start*_NS/header.rate), quality, segment=header.name))
    return output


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
    """按每列时基、偏移、增益和分段解析。缺失分段保留完整主时轴和缺口，单文件缺件报错。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    name = header or source.primary
    head = wfdb_header(source, name=name, cancel=cancel)
    blocks, missing = [], []
    layout = None
    if not head.segments:
        blocks.extend(_blocks(source, name, head, token, cancel))
    else:
        start = 0
        left = source.limits.decoded_bytes
        identity = None
        for number, row in enumerate(head.rows):
            cancel.check()
            parts = row.split()
            if len(parts) != 2 or len(parts[1]) > 18 or not parts[1].isdigit():
                raise MedicalError("wfdb.segment")
            label, length = parts[0], int(parts[1])
            if number == 0 and length == 0 and label != "~":
                path = source.related(label+".hea", relative_to=name)
                info = _header(source, path, cancel, template=True)
                if info.samples or info.segments or info.rate != head.rate or info.count != head.count:
                    raise MedicalError("wfdb.layout")
                specs = [_layout(v,i,template=True) for i,v in enumerate(info.rows)]
                layout = {s[3].key: (s[3].unit, s[6]) for s in specs}
                if len(layout) != head.count:
                    raise MedicalError("wfdb.ambiguous_channel")
                continue
            if not 0 < length <= head.samples-start:
                raise MedicalError("wfdb.segment")
            if label != "~":
                try:
                    path = source.related(label+".hea", relative_to=name)
                    sub = wfdb_header(source, name=path, cancel=cancel)
                    if (sub.segments or (sub.rate, sub.samples) != (head.rate, length)
                            or sub.count > head.count or layout is None and sub.count != head.count):
                        raise MedicalError("wfdb.segment")
                    specs = [_layout(row, i) for i, row in enumerate(sub.rows)]
                    keys = tuple((s[3].key, s[3].unit, s[6]) for s in specs)
                    if layout is None:
                        if identity is not None and keys != identity:
                            raise MedicalError("wfdb.layout")
                        identity = keys
                    group = _blocks(source, path, sub, token, cancel, start, layout=layout, room=left)
                    for block in group:
                        left -= block.raw.nbytes+block.quality.nbytes
                        blocks.append(block)
                except MedicalError as error:
                    if error.code != "missing_part":
                        raise
                    missing.append((start, length, "missing_part"))
            else:
                missing.append((start, length, "gap"))
            start += length
        if start != head.samples or not blocks:
            raise MedicalError("wfdb.segment")
    events = ()
    if annotations is not None:
        key = source.related(annotations, relative_to=name)
        events = wfdb_events(source.read(key, cancel=cancel), head.rate, labels=labels,
                             max_events=source.limits.max_elements)
    cancel.check()
    extent = (0,round(head.samples*_NS/head.rate))
    gaps = tuple((round(start*_NS/head.rate), round((start+length)*_NS/head.rate), kind)
                 for start, length, kind in missing)
    return SignalWindow(tuple(blocks), events, extent=extent, gaps=gaps)
