# -*- coding: utf-8 -*-
"""只读来源、时钟、信号块与显示窗口。数值数组不借用可被宿主改写的内存。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite
from threading import Lock
from types import MappingProxyType

import numpy as np

from ._source import SourceToken


def readonly(value, *, dtype=None, ndim=None):
    """经不可变字节缓冲取得连续、不可重新启用写权限的数值视图。"""
    a = np.asarray(value, dtype=dtype)
    if a.dtype.kind not in "biuf" or (ndim is not None and a.ndim != ndim):
        raise ValueError("array.shape")
    return np.frombuffer(a.tobytes(), dtype=a.dtype).reshape(a.shape)


class BufferLease:
    """独立读租约。最后一个引用释放后在锁外通知所有者，GPU 可另持一个引用。"""

    def __init__(self, data, release: Callable | None = None, *, capacity=1 << 30):
        a = np.asarray(data)
        if a.nbytes > capacity:
            raise ValueError("capacity")
        self._shared = [Lock(), readonly(a), release, 1]
        self._closed = False

    @property
    def array(self):
        with self._shared[0]:
            if self._closed:
                raise RuntimeError("closed")
            return self._shared[1]

    def retain(self) -> BufferLease:
        with self._shared[0]:
            if self._closed:
                raise RuntimeError("closed")
            child = object.__new__(BufferLease)
            child._shared = self._shared
            child._closed = False
            self._shared[3] += 1
            return child

    def close(self):
        callback = None
        with self._shared[0]:
            if not self._closed:
                self._closed = True
                self._shared[3] -= 1
                if self._shared[3] == 0:
                    callback = self._shared[2]
                    self._shared[1:3] = [None, None]
        if callback is not None:
            callback()

    def __enter__(self):
        return self.array

    def __exit__(self, *_):
        self.close()


@dataclass(frozen=True, slots=True)
class DocumentRef:
    """不可变的对象引用，不携带业务身份或文件路径。"""

    token: SourceToken
    key: str
    revision: int = 0
    parser: str = ""
    mapping: str = ""
    fields: tuple = ()

    def __post_init__(self):
        if not self.key or self.revision < 0 or not isinstance(self.token, SourceToken):
            raise ValueError("reference")
        object.__setattr__(self, "fields", tuple(self.fields))


@dataclass(frozen=True, slots=True)
class ClockMap:
    """将采集时刻映射到本地单调时钟，整数单位均为纳秒。"""

    source_ns: int
    local_ns: int
    error_ns: int
    ratio: Fraction = Fraction(1)

    def __post_init__(self):
        if self.error_ns < 0 or self.ratio <= 0:
            raise ValueError("clock")
        object.__setattr__(self, "ratio", Fraction(self.ratio))

    def local(self, stamp_ns: int) -> int:
        return self.local_ns + round((stamp_ns - self.source_ns) * self.ratio)


@dataclass(frozen=True, slots=True)
class Channel:
    """物理值等于 (原始样本 − 零位) 乘 scale。未标定只提供原值。"""

    key: str
    unit: str = ""
    scale: float | None = None
    zero: float = 0.0
    label: str = ""
    calibration: str = ""

    def __post_init__(self):
        if not self.key or not isfinite(self.zero) or (self.scale is not None and (
                not isfinite(self.scale) or not self.scale or not self.unit)):
            raise ValueError("channel")

    def physical(self, value):
        if self.scale is None:
            return None
        return (value - self.zero) * self.scale


@dataclass(frozen=True, slots=True, eq=False)
class SignalBlock:
    """同采样时钟的一组数据，形状为样本数 × 通道数。异频通道分别提交。"""

    token: SourceToken
    channels: tuple[Channel, ...]
    raw: np.ndarray
    rate: Fraction
    first_seq: int = 0
    first_ns: int = 0
    quality: np.ndarray | None = None
    times_ns: np.ndarray | None = None
    segment: str = ""
    revision: int = 0
    _end_ns: int = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        channels = tuple(self.channels)
        if (not isinstance(self.token, SourceToken) or not channels or
                len({c.key for c in channels}) != len(channels)):
            raise ValueError("channels")
        rate = Fraction(str(self.rate))
        if rate <= 0 or rate > 1_000_000_000 or self.first_seq < 0 or self.revision < 0:
            raise ValueError("sample.clock")
        if any(type(v) is not int for v in (self.first_seq, self.first_ns)):
            raise TypeError("sample.index")
        source = np.asarray(self.raw)
        if source.dtype.kind == "O":
            source = np.asarray(self.raw, dtype=float)
        if source.ndim == 1 and len(channels) == 1:
            source = source[:, None]
        raw = readonly(source, ndim=2)
        if len(raw) == 0 or raw.shape[1] != len(channels):
            raise ValueError("sample.shape")
        if self.quality is None:
            quality = np.zeros(raw.shape, dtype=np.uint16)
        else:
            quality = np.asarray(self.quality)
            if quality.ndim == 1 and len(channels) == 1:
                quality = quality[:, None]
            if (quality.shape != raw.shape or quality.dtype.kind not in "biu"
                    or np.any(quality < 0) or np.any(quality > 65535)):
                raise ValueError("sample.quality")
            quality = quality.astype(np.uint16, copy=True)
        quality[~np.isfinite(raw)] |= 1
        if self.times_ns is not None:
            times = readonly(self.times_ns, ndim=1)
            if (times.dtype.kind not in "iu" or len(times) != len(raw)
                    or times[0] != self.first_ns or np.any(times[1:] <= times[:-1])):
                raise ValueError("sample.times")
            object.__setattr__(self, "times_ns", times)
        object.__setattr__(self, "channels", channels)
        object.__setattr__(self, "rate", rate)
        object.__setattr__(self, "raw", raw)
        object.__setattr__(self, "quality", readonly(quality))
        # 同步多路和冻结快照共用时间边界，避免每次重画都遍历分数时钟。
        end = (int(self.times_ns[-1]) + round(1_000_000_000 / rate) if self.times_ns is not None
               else self.first_ns + round(len(raw) * 1_000_000_000 / rate))
        object.__setattr__(self, "_end_ns", end)

    @property
    def end_seq(self):
        return self.first_seq + len(self.raw)

    def time_ns(self, seq: int) -> int:
        """按原始样本编号取得源时刻，不从绘制坐标反算。"""
        offset = seq - self.first_seq
        if offset < 0 or offset >= len(self.raw):
            raise IndexError(seq)
        if self.times_ns is not None:
            return int(self.times_ns[offset])
        return self.first_ns + round(offset * 1_000_000_000 / self.rate)

    @property
    def end_ns(self):
        """半开时间窗的右端。"""
        return self._end_ns

    def timestamps(self):
        if self.times_ns is not None:
            return self.times_ns
        return self.first_ns + np.rint(np.arange(len(self.raw)) * float(1_000_000_000 / self.rate)).astype("int64")

    def slice(self, start, stop):
        if not 0 <= start < stop <= len(self.raw):
            raise IndexError("range")
        return SignalBlock(self.token, self.channels, self.raw[start:stop], self.rate,
                           self.first_seq + start, self.time_ns(self.first_seq + start),
                           self.quality[start:stop], None if self.times_ns is None else self.times_ns[start:stop],
                           self.segment, self.revision)


@dataclass(frozen=True, slots=True)
class SignalEvent:
    """源纳秒时刻和原始事件身份。空通道键表示全局。附加字节仅供宿主核对。"""

    time_ns: int
    label: str
    channel: str = ""
    duration_ns: int | None = None
    sequence: int | None = None
    code: int | str = ""
    subtype: int = 0
    number: int = 0
    auxiliary: bytes = b""

    def __post_init__(self):
        if (type(self.time_ns) is not int or not isinstance(self.label, str)
                or not isinstance(self.channel, str) or not isinstance(self.auxiliary, bytes)
                or self.duration_ns is not None and (type(self.duration_ns) is not int or self.duration_ns < 0)
                or self.sequence is not None and (type(self.sequence) is not int or self.sequence < 0)
                or not isinstance(self.code, (int, str)) or type(self.subtype) is not int or type(self.number) is not int):
            raise ValueError("sample.event")


@dataclass(frozen=True, slots=True)
class SignalWindow:
    """冻结窗口持有不可变数据块，实时队列覆盖不会改变读数。"""

    blocks: tuple[SignalBlock, ...]
    events: tuple[tuple[int, str], ...] = ()
    extent: tuple[int, int] | None = None
    gaps: tuple[tuple[int, int, str], ...] = ()
    annotations: tuple[SignalEvent, ...] = ()

    def __post_init__(self):
        blocks = tuple(self.blocks)
        if not blocks or any(b.token != blocks[0].token for b in blocks):
            raise ValueError("sample.source")
        if self.extent is not None:
            a, b = self.extent
            if (type(a) is not int or type(b) is not int or a >= b
                    or any(part.first_ns < a or part.end_ns > b+1 for part in blocks)):
                raise ValueError("sample.extent")
            object.__setattr__(self, "extent", (a, b))
        gaps = tuple((int(a), int(b), str(reason)) for a, b, reason in self.gaps)
        if any(a >= b or not reason for a, b, reason in gaps):
            raise ValueError("sample.gaps")
        object.__setattr__(self, "gaps", gaps)
        object.__setattr__(self, "blocks", blocks)
        records = tuple(self.annotations)
        events = tuple((int(stamp), str(text)) for stamp, text in self.events)
        if records:
            if any(not isinstance(x, SignalEvent) for x in records):
                raise ValueError("sample.event")
            pairs = tuple((x.time_ns, x.label) for x in records)
            if events and pairs != events:
                raise ValueError("sample.event")
            events = pairs
        else:
            records = tuple(SignalEvent(t, text) for t, text in events)
        object.__setattr__(self, "events", events)
        object.__setattr__(self, "annotations", records)

    @property
    def token(self):
        return self.blocks[0].token

    @property
    def start_ns(self):
        return self.extent[0] if self.extent else min(b.first_ns for b in self.blocks)

    @property
    def end_ns(self):
        return self.extent[1] if self.extent else max(b.end_ns for b in self.blocks)


def frozen(value):
    """递归冻结宿主交付的可显示字段，拒绝携带任意业务对象。"""
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): frozen(data) for key, data in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(map(frozen, value))
    if isinstance(value, (str, bytes, bool, int, float, type(None))):
        return value
    raise TypeError("field.value")

@dataclass(frozen=True, slots=True)
class Electrode:
    """宿主定义的电极键、标签和头顶平面归一化坐标。与波形通道无隐式映射。"""

    key: str
    label: str
    x: float
    y: float

    def __post_init__(self):
        if (any(not isinstance(v, str) or not v or len(v) > 256 for v in (self.key, self.label))
                or any(type(v) not in (int, float) or not -1 <= v <= 1 for v in (self.x, self.y))
                or self.x**2 + self.y**2 > 1.000001):
            raise ValueError("electrode.position")
