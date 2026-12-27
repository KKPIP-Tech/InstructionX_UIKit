# -*- coding: utf-8 -*-
"""外部设备表格的显式字段映射。数字、时间和缺测码均来自调用方。"""

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from io import StringIO
from math import isfinite

from .models import Channel, SignalBlock, SignalWindow
from .source import CancelToken, MedicalError, SourceSet


@dataclass(frozen=True, slots=True)
class SignalColumn:
    """valid 指向仅含 0 或 1 的列。若指定 quality，则所有非零位均保留为失效原因。"""

    field: str
    channel: Channel
    missing: tuple = ()
    valid: str = ""
    quality: str = ""

    def __post_init__(self):
        if not self.field or not isinstance(self.channel, Channel):
            raise MedicalError("column")
        object.__setattr__(self, "missing", tuple(self.missing))


@dataclass(frozen=True, slots=True)
class SignalMapping:
    """时间戳乘 time_scale_ns 得到纳秒。未指定时间列时由显式 rate 提供均匀时基。"""

    columns: tuple[SignalColumn, ...]
    rate: Fraction
    time: str = ""
    time_scale_ns: int = 0
    seq: str = ""
    segment: str = ""
    decimal: str = "."
    delimiter: str = ","
    encoding: str = "utf-8-sig"
    version: str = "1"

    def __post_init__(self):
        columns = tuple(self.columns)
        if (not columns or not self.version or len({c.field for c in columns}) != len(columns)
                or len({c.channel.key for c in columns}) != len(columns)):
            raise MedicalError("column")
        try:
            rate = Fraction(str(self.rate))
        except (ValueError, ZeroDivisionError):
            raise MedicalError("timebase") from None
        if rate <= 0 or rate > 1_000_000_000 or self.time and (
                type(self.time_scale_ns) is not int or self.time_scale_ns <= 0):
            raise MedicalError("timebase")
        if (self.decimal not in (".", ",") or len(self.delimiter) != 1
                or self.delimiter == self.decimal or self.delimiter in '\r\n"'):
            raise MedicalError("decimal")
        object.__setattr__(self, "columns", columns)
        object.__setattr__(self, "rate", rate)


def _number(cell, decimal="."):
    value = str(cell).strip()
    if (not value or any(c not in "0123456789+-eE" + decimal for c in value)
            or len(value) > 128):
        raise MedicalError("number")
    try:
        result = Decimal(value.replace(decimal, "."))
        if not result.is_finite() or abs(result.adjusted()) > 308:
            raise MedicalError("number")
        return result
    except InvalidOperation:
        raise MedicalError("number") from None


def _integer(cell, *, scale=1, decimal="."):
    value = _number(cell, decimal) * scale
    if value != value.to_integral_value() or abs(value) >= 2**63:
        raise MedicalError("integer")
    return int(value)


def _sample(row,c,decimal):
    cell = row[c.field]
    missing = cell is None or isinstance(cell, str) and not cell.strip()
    number = float("nan") if missing else float(_number(cell, decimal))
    if not missing and (not isfinite(number) or abs(number) > 2**53):
        raise MedicalError("precision")
    q = _integer(row[c.quality]) if c.quality else 0
    valid = _integer(row[c.valid]) if c.valid else 1
    if not 0 <= q <= 65535 or valid not in (0, 1):
        raise MedicalError("quality")
    return number, q | int(missing or not valid or number in c.missing)


def _rows(rows, token, mapping, limits, cancel):
    m = mapping
    columns = tuple(c.channel for c in m.columns)
    blocks, values, flags, times = [], [], [], []
    previous = segment = None

    def finish():
        if times:
            blocks.append(SignalBlock(token, columns, values, m.rate, previous + 1 - len(times),
                                      times[0], flags, times if m.time else None, segment))
            values.clear()
            flags.clear()
            times.clear()

    try:
        for index, row in enumerate(rows):
            if index % 512 == 0:
                cancel.check()
            if (index+1) * len(columns) > limits.max_elements:
                raise MedicalError("limit")
            limits.product(index+1, len(columns), itemsize=18)
            if not isinstance(row, dict) or None in row:
                raise MedicalError("column")
            seq = _integer(row[m.seq]) if m.seq else index
            stamp = (_integer(row[m.time], scale=m.time_scale_ns, decimal=m.decimal) if m.time else
                     round(seq * 1_000_000_000 / m.rate))
            part = str(row[m.segment]) if m.segment else ""
            if seq < 0 or times and (stamp <= times[-1] or (segment == part and seq <= previous)):
                raise MedicalError("order")
            if times and (seq != previous + 1 or segment != part or
                          stamp - times[-1] > 1.5 * 1_000_000_000 / float(m.rate)):
                finish()
                if len(blocks) >= limits.max_frames:
                    raise MedicalError("limit")
            previous, segment = seq, part
            sample, quality = [], []
            for c in m.columns:
                number, flags_value = _sample(row,c,m.decimal)
                sample.append(number)
                quality.append(flags_value)
            times.append(stamp)
            values.append(sample)
            flags.append(quality)
        finish()
    except KeyError:
        raise MedicalError("column") from None
    if not blocks:
        raise MedicalError("empty")
    cancel.check()
    return SignalWindow(tuple(blocks))


def read_signal_csv(source: SourceSet, token, mapping: SignalMapping, *, cancel=None):
    """只读明确指定的列，保留无效原码。无映射或列名歧义直接拒绝解释。"""
    if not isinstance(mapping, SignalMapping):
        raise MedicalError("mapping")
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    try:
        data = source.read(cancel=cancel).decode(mapping.encoding)
        table = csv.reader(StringIO(data, newline=""), delimiter=mapping.delimiter, strict=True)
        fields = next(table, [])
        if not fields or len(set(fields)) != len(fields) or not all(fields):
            raise MedicalError("column")

        def records():
            for row in table:
                if len(row) != len(fields):
                    raise MedicalError("column")
                yield dict(zip(fields, row))

        return _rows(records(), token, mapping, source.limits, cancel)
    except (csv.Error, LookupError, UnicodeError):
        raise MedicalError("csv") from None


def read_signal_json(source: SourceSet, token, mapping: SignalMapping, *, records=(), cancel=None):
    """按明示路径选择对象行数组。只接受无重复键、有限数值和指定时基。"""
    import json

    if not isinstance(mapping, SignalMapping):
        raise MedicalError("mapping")
    cancel = cancel or CancelToken(source.limits.timeout_ms)

    def unique(pairs):
        if len(pairs) != len(dict(pairs)):
            raise MedicalError("column")
        return dict(pairs)

    def invalid(_):
        raise MedicalError("number")

    try:
        value = json.loads(source.read(cancel=cancel).decode(mapping.encoding), object_pairs_hook=unique,
                           parse_float=Decimal, parse_constant=invalid)
        for key in records:
            value = value[key]
        if not isinstance(value, list):
            raise MedicalError("records")
        return _rows(value, token, mapping, source.limits, cancel)
    except MedicalError:
        raise
    except (LookupError, ValueError, RecursionError, TypeError):
        raise MedicalError("json") from None
