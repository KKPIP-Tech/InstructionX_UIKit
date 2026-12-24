# -*- coding: utf-8 -*-
"""仪表输入通道。一次写入替换整个快照，独立有序读数拒绝回退。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from math import isfinite

from .model import DataMap, FrameMeta, Reading, SequenceGate

# 单位别名只统一等价拼写。不同量纲及参考系换算由外部完成。
_ALIASES = {
    "°": "deg", "kn": "kt", "°/s": "deg_s", "°/min": "deg_min", "m/s": "m_s",
    "cm/s": "cm_s", "ft/min": "ft_min", "l/h": "l_h", "m³": "m3", "m³/h": "m3_h",
    "%": "pct", "°c": "celsius", "kn·m": "kn_m", "nm_torque": "n_m",
}
_UNITS = {
    "deg": "°", "kt": "kt", "nm": "NM", "m": "m", "cm": "cm", "ft": "ft", "deg_s": "°/s",
    "deg_min": "°/min", "m_s": "m/s", "cm_s": "cm/s", "ft_min": "ft/min", "s": "s",
    "ms": "ms", "h": "h", "hz": "Hz", "khz": "kHz", "mhz": "MHz", "kg": "kg", "l": "L",
    "l_h": "L/h", "m3": "m³", "m3_h": "m³/h", "pct": "%", "rpm": "rpm", "celsius": "°C",
    "hpa": "hPa", "psi": "psi", "v": "V", "a": "A", "kw": "kW", "kn_force": "kN",
    "kn_m": "kN·m", "n_m": "N·m",
}


def unit_name(kind: str) -> str:
    return _UNITS.get(kind, "")


def finite(value):
    return type(value) in (float, int) and -1e300 <= value <= 1e300 and isfinite(value)


def matches(kind: str, value) -> bool:
    """仅判断结构。数组保留原始索引，成员交给使用该列的绘制器逐个校验。"""
    if value is None:
        return False
    if kind.endswith("[]"):
        return isinstance(value, tuple) or getattr(value, "ndim", 0) > 0
    if kind == "point":
        return (isinstance(value, tuple) and len(value) == 2 and all(finite(x) for x in value)
                and abs(value[0]) <= 90 and abs(value[1]) <= 180)
    if kind == "str":
        return isinstance(value, str)
    if kind == "datetime":
        return isinstance(value, datetime) and value.utcoffset() is not None
    if kind == "bool":
        return isinstance(value, bool)
    if kind == "int":
        return type(value) is int and finite(value)
    if kind and kind[0].isupper():
        return isinstance(value, Mapping)
    return finite(value)


def _check(kind, reading):
    if reading.quality in ("missing", "stale", "invalid"):
        return reading
    unit = reading.unit.strip().lower()
    declared = kind.removesuffix("[]").removesuffix("[]").rstrip("?")
    if declared == "deg_min" and unit in ("deg_s", "°/s") and finite(reading.value):
        reading = replace(reading, value=reading.value * 60, unit="deg_min")
        unit = "deg_min"
    if unit and declared in _UNITS and _ALIASES.get(unit, unit) != declared:
        return replace(reading, quality="invalid")
    if not matches(kind, reading.value):
        return replace(reading, quality="invalid")
    return reading


def _quality(frame: FrameMeta, reading: Reading, now: float) -> str:
    own, shared = reading.status(now), frame.status(now)
    if own in ("invalid", "missing"):
        return own
    if shared in ("invalid", "missing"):
        return shared
    if "stale" in (own, shared):
        return "stale"
    return "suspect" if "suspect" in (own, shared) else "valid"


class Channels:
    """一个显示快照及其当前质量。历史和数据采集归调用方。"""

    def __init__(self, fields: Mapping[str, str], payload=DataMap):
        self.fields = fields
        self.payload = payload
        self.gate = SequenceGate()
        self.packet = None
        self.readings = {key: Reading() for key in fields}
        self.states = dict.fromkeys(fields, "missing")
        self.deadline = None

    def publish(self, data, now: float) -> bool:
        """拒收整帧旧包时不改变时效和字段。清空保留会话，回放重置单独处理。"""
        if data is None:
            self.packet = None
            self.readings = {key: Reading() for key in self.fields}
            return True
        if not isinstance(data, Mapping):
            raise TypeError("请传入仪表快照或字段映射")
        if isinstance(data, DataMap) and type(data) not in (DataMap, self.payload):
            raise TypeError(f"此仪表需要 {self.payload.__name__}")
        unknown = data.keys() - self.fields.keys()
        if unknown:
            raise TypeError(f"未知字段 {unknown}")
        packet = data if type(data) is self.payload else self.payload(data)
        frame = packet.meta.received(now)
        if not self.gate.accept(frame):
            return False
        readings = {}
        updates = {}
        for key, kind in self.fields.items():
            value = packet.get(key)
            if isinstance(value, Reading):
                if not self.gate.accept(value, key):
                    readings[key] = self.readings[key]
                    updates[key] = self.packet.get(key) if self.packet is not None else None
                    continue
                reading = value.received(now)
                if reading is not value:
                    updates[key] = reading
            else:
                reading = Reading(value, source=frame.source, channel=key, session=frame.session,
                                  sampled_at=frame.sampled_at, received_at=frame.received_at)
            readings[key] = _check(kind.rstrip("?"), reading)
        if updates:
            packet = self.payload(dict(packet) | updates, meta=frame)
        elif frame is not packet.meta:
            packet = self.payload(packet, meta=frame)
        self.packet, self.readings = packet, readings
        return True

    def refresh(self, now):
        """只安排最早的有效截止时刻，返回按字段声明顺序产生的状态变化。"""
        frame = self.packet.meta if self.packet is not None else FrameMeta()
        changes, deadlines = [], []
        for key, reading in self.readings.items():
            state = _quality(frame, reading, now)
            if state != self.states[key]:
                changes.append((key, self.states[key], state))
                self.states[key] = state
            if state in ("valid", "suspect"):
                for end in (frame.deadline(), reading.deadline()):
                    if end is not None and isfinite(end):
                        deadlines.append(end)
        self.deadline = min(deadlines, default=None)
        return changes

    def value(self, field: str, *, trusted: bool = False):
        """失效立即撤下值。派生几何和预测还须拒绝可疑读数。"""
        state = self.states[field]
        if state == "valid" or (state == "suspect" and not trusted):
            return self.readings[field].value
        return None
