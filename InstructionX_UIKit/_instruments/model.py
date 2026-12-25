# -*- coding: utf-8 -*-
"""不可变仪表快照。采集时间只作标注，时效只使用宿主的单调时钟。"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from math import isfinite
from numbers import Real
from types import MappingProxyType
from typing import Any, Generic, TypeVar

_T = TypeVar("_T")
_STATES = {"valid", "missing", "invalid", "stale", "suspect"}


class _FrozenSequence(tuple):
    """只有经逐项冻结的序列可安全地跨快照复用。普通元组仍可能包含可变列表。"""

    __slots__ = ()

    def __new__(cls, values):
        return tuple.__new__(cls, (freeze(value) for value in values))


def freeze(value: Any) -> Any:
    """阻断宿主修改。矩阵由只读字节持有，禁止从底层重新开启写入。"""
    if value is None or isinstance(value, (str, bytes, datetime, Reading, DataMap)) or type(value) is _FrozenSequence:
        return value
    if type(value).__module__.split(".")[0] == "numpy":
        import numpy as np
        if isinstance(value, np.ndarray):
            if value.dtype.kind not in "biuf":
                raise TypeError("矩阵只接受布尔、整数或浮点数")
            # 只信任以不可变 bytes 为最终所有者的连续矩阵。单设只读标记的外部
            # 数组仍可能通过另一视图写入。独立视图同时隔离对 shape 的修改。
            if value.flags.c_contiguous and not value.flags.writeable:
                owner = value.base
                while type(owner) is np.ndarray:
                    owner = owner.base
                if type(owner) is bytes:
                    return value.view()
            return np.frombuffer(value.tobytes(), dtype=value.dtype).reshape(value.shape)
        if isinstance(value, np.generic):
            scalar = value.item()
            if isinstance(scalar, np.generic):
                if isinstance(scalar, np.floating):
                    return float(scalar)
                raise TypeError("需要实数标量")
            return freeze(scalar)
    if isinstance(value, (int, float, bool)):
        return value
    if isinstance(value, Mapping):
        if not all(isinstance(k, str) for k in value):
            raise TypeError("字段名必须是字符串")
        return MappingProxyType({k: freeze(v) for k, v in value.items()})
    if isinstance(value, (tuple, list)):
        return _FrozenSequence(value)
    raise TypeError(f"无法冻结仪表字段 {type(value).__name__}")


def _check_time(record: FrameMeta | Reading) -> None:
    for key in ("source", "channel", "session", "quality", "reason"):
        if not isinstance(getattr(record, key), str):
            raise TypeError(key)
    if record.quality not in _STATES:
        raise ValueError("未知读数状态")
    if record.sequence is not None and (type(record.sequence) is not int or record.sequence < 0):
        raise ValueError("序号必须是非负整数")
    if record.sampled_at is not None and (
        not isinstance(record.sampled_at, datetime) or record.sampled_at.utcoffset() is None
    ):
        raise ValueError("采集时刻必须带时区")
    for key in ("received_at", "ttl_s"):
        value = getattr(record, key)
        if value is not None and (not isinstance(value, Real) or isinstance(value, bool)
                                  or not isfinite(value) or (key == "ttl_s" and value < 0)):
            raise ValueError(key)


class _Lifetime:
    __slots__ = ()

    def received(self, now: float):
        """首次接收时补单调时间，转发时保留原时刻，避免延长有效期。"""
        if self.received_at is not None or self.ttl_s is None:
            return self
        return replace(self, received_at=now)

    def deadline(self) -> float | None:
        """返回单调时钟上的失效时刻。静态读数没有截止时间。"""
        if self.ttl_s is not None and self.received_at is not None:
            return self.received_at + self.ttl_s
        return None

    def status(self, now: float) -> str:
        """按指定单调时间计算状态，不把上游报错覆盖成普通过期。"""
        if self.quality in ("invalid", "missing", "stale"):
            return self.quality
        end = self.deadline()
        return "stale" if end is not None and now >= end else self.quality


@dataclass(frozen=True, slots=True)
class FrameMeta(_Lifetime):
    """一个发布单元共用的来源、顺序、质量和有效期。"""

    source: str = ""
    channel: str = ""
    session: str = ""
    sequence: int | None = None
    sampled_at: datetime | None = None
    received_at: float | None = None
    ttl_s: float | None = None
    quality: str = "valid"
    reason: str = ""

    def __post_init__(self):
        _check_time(self)


@dataclass(frozen=True, slots=True)
class Reading(_Lifetime, Generic[_T]):
    """带单位和基准的单路输入。零值有效，缺失和非有限值分别处理。"""

    value: _T | None = None
    unit: str = ""
    reference: str = ""
    source: str = ""
    channel: str = ""
    session: str = ""
    sequence: int | None = None
    sampled_at: datetime | None = None
    received_at: float | None = None
    ttl_s: float | None = None
    quality: str = "valid"
    reason: str = ""

    def __post_init__(self):
        _check_time(self)
        if not isinstance(self.unit, str) or not isinstance(self.reference, str):
            raise TypeError("单位和基准必须是字符串")
        value = freeze(self.value)
        object.__setattr__(self, "value", value)
        if self.quality in ("valid", "suspect"):
            if value is None:
                object.__setattr__(self, "quality", "missing")
            elif isinstance(value, float) and not isfinite(value):
                object.__setattr__(self, "quality", "invalid")


class DataMap(Mapping[str, Any]):
    """命名字段的完整快照。可传入映射或关键字，meta 保留给整帧时序。"""

    __slots__ = ("_data", "_meta")

    def __init__(self, fields: Mapping[str, Any] | None = None, /, *,
                 meta: FrameMeta | None = None, **values: Any):
        if fields is not None and not isinstance(fields, Mapping):
            raise TypeError("仪表需要命名字段映射")
        if meta is not None and not isinstance(meta, FrameMeta):
            raise TypeError("meta 需要 FrameMeta")
        if fields is not None and values.keys() & fields.keys():
            raise TypeError("重复提供了同名字段")
        if meta is None:
            meta = fields.meta if isinstance(fields, DataMap) else FrameMeta()
        data = fields._data if isinstance(fields, DataMap) and not values else freeze(
            dict(fields or {}) | values
        )
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_meta", meta)

    def __setattr__(self, name, value):
        raise AttributeError("仪表快照不可修改")

    def __delattr__(self, name):
        raise AttributeError("仪表快照不可修改")

    @property
    def meta(self) -> FrameMeta:
        """取得整帧元数据，字段独立时效与整帧时效同时生效。"""
        return self._meta

    def __len__(self) -> int:
        return len(self._data)

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)


class FlightFrame(DataMap):
    """六组飞行仪表共用的同帧数据。"""
    __slots__ = ()


class VesselFrame(DataMap):
    """六组航行仪表共用的同帧数据。"""
    __slots__ = ()


class PanelFrame(DataMap):
    """组合仪表的一次完整发布。"""
    __slots__ = ()


class EchoFrame(DataMap):
    """回波和有效掩码的同一发布单元。"""
    __slots__ = ()


class TargetBatch(DataMap):
    """一个来源完整的目标集合，空序列也表示一次观测。"""
    __slots__ = ()


class ViewState(DataMap):
    """宿主提供的视口参数和配准信息。"""
    __slots__ = ()


class SequenceGate:
    """只记活动会话和高水位。会话切换须由宿主明确声明。"""

    def __init__(self):
        self._streams: dict[tuple[str, str], tuple[str, int | None]] = {}

    def activate(self, source: str, channel: str, session: str) -> None:
        key = (source, channel)
        if not all(isinstance(x, str) for x in (*key, session)):
            raise TypeError("来源、通道和会话必须是字符串")
        if key not in self._streams or self._streams[key][0] != session:
            self._put(key, session, None)

    def _put(self, key, session, sequence):
        if key not in self._streams and len(self._streams) >= 1024:
            raise ValueError("单个仪表最多跟踪 1024 路有序通道")
        self._streams[key] = session, sequence

    def staged(self) -> SequenceGate:
        """复制有限的时序表，整帧校验通过后才替换当前表。"""
        gate = SequenceGate()
        gate._streams = self._streams.copy()
        return gate

    def accept(self, reading: FrameMeta | Reading, fallback: str = "") -> bool:
        key = reading.source, reading.channel or fallback
        session, high = self._streams.get(key, (reading.session, None))
        if reading.session != session:
            return False
        seq = reading.sequence
        if high is not None and (seq is None or seq <= high):
            return False
        if seq is not None or session:
            self._put(key, session, seq)
        return True

    def clear(self):
        self._streams.clear()
