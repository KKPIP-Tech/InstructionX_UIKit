# -*- coding: utf-8 -*-
"""响度测量资料。整段与选区结果来自测量服务，历史曲线不参与积分。"""

from bisect import bisect_left
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite

from .edits import identity
from .timing import MediaWindow, rational


@dataclass(frozen=True, slots=True)
class LoudnessSession:
    id: int
    bus: str
    start: Fraction
    method: str
    momentary_window: Fraction
    short_window: Fraction

    def __post_init__(self):
        for key in ("start", "momentary_window", "short_window"):
            object.__setattr__(self, key, rational(getattr(self, key)))
        if (type(self.id) is not int or not self.bus or not self.method
                or min(self.momentary_window, self.short_window) <= 0):
            raise ValueError("响度会话或测量窗无效")


@dataclass(frozen=True, slots=True)
class LoudnessMetrics:
    """每个时刻可以独立缺项。coverage 为这一次更新覆盖的半开时间窗，空元组代表断流。"""

    session_id: int
    serial: int
    at: Fraction
    momentary: float | None = None
    short_term: float | None = None
    integrated: float | None = None
    lra_lu: float | None = None
    max_tp: float | None = None
    valid: tuple | None = None
    coverage: tuple | None = None
    reason: str = ""

    fields = ("momentary", "short_term", "integrated", "lra_lu", "max_tp")

    def __post_init__(self):
        if type(self.session_id) is not int or type(self.serial) is not int or self.serial < 0:
            raise ValueError("测量序号无效")
        object.__setattr__(self, "at", rational(self.at))
        if self.coverage is not None:
            spans = tuple(self.coverage)
            if any(not isinstance(w, MediaWindow) or w.end > self.at
                   or (i and spans[i-1].end > w.start) for i, w in enumerate(spans)):
                raise ValueError("测量覆盖范围无效")
            object.__setattr__(self, "coverage", spans)
        values = tuple(getattr(self, k) for k in self.fields)
        bits = tuple(v is not None for v in values) if self.valid is None else tuple(self.valid)
        if len(bits) != 5 or any(ok and (v is None or not isfinite(v)) for ok, v in zip(bits, values)):
            raise ValueError("有效位与读数不一致")
        object.__setattr__(self, "valid", bits)

    def reading(self, key):
        return getattr(self, key) if self.valid[self.fields.index(key)] else None

    def deviation(self, target):
        value = self.reading("integrated")
        return None if target is None or value is None else value-target


@dataclass(frozen=True, slots=True)
class LoudnessRequest:
    session: LoudnessSession
    interval: MediaWindow
    kind: str = "measure"
    operation_id: str = field(default_factory=identity)


class LoudnessSeries:
    """按测量时间保存，允许原时刻修订；同一时刻不增加点数或时长。"""

    def __init__(self, session, *, capacity=65536):
        if type(capacity) is not int or capacity < 2:
            raise ValueError("读数容量至少为二")
        self.session, self.capacity = session, capacity
        self.times, self.snapshots, self.spans = [], [], []
        self._start = session.start
        self.version = 0

    @property
    def latest(self):
        return self.snapshots[-1] if self.snapshots else None

    def append(self, value):
        if value.session_id != self.session.id or value.at < self._start:
            return False
        idx = bisect_left(self.times, value.at)
        if idx < len(self.times) and (self.times[idx] != value.at or self.snapshots[idx].serial >= value.serial):
            return False
        if idx == len(self.times) and self.latest and self.latest.serial >= value.serial:
            return False
        start = self.times[idx-1] if idx else self._start
        spans = value.coverage
        if spans is None:
            spans = (MediaWindow(start, value.at),) if value.at > start else ()
        if spans and spans[0].start < start:
            raise ValueError("本次测量覆盖范围不得与前次重叠")
        if idx == len(self.times):
            if len(self.times) == self.capacity:
                self._start = self.times.pop(0)
                self.snapshots.pop(0)
                self.spans.pop(0)
            self.times.append(value.at)
            self.snapshots.append(value)
            self.spans.append(spans)
        else:
            self.snapshots[idx], self.spans[idx] = value, spans
        self.version += 1
        return True

    def gaps(self, interval):
        start, end = interval.start, interval.end
        gaps = []
        for i in range(bisect_left(self.times, start), len(self.times)):
            for w in self.spans[i]:
                if w.start >= end:
                    break
                if w.start > start:
                    gaps.append(MediaWindow(start, w.start))
                start = max(start, w.end)
            if self.times[i] >= end:
                break
        if start < end:
            gaps.append(MediaWindow(start, end))
        return tuple(gaps)

    def nearest(self, when):
        when = rational(when)
        i = bisect_left(self.times, when)
        if i == len(self.times):
            return None
        if self.times[i] == when:
            return self.snapshots[i]
        if not any(w.start <= when < w.end for w in self.spans[i]):
            return None
        if i and when-self.times[i-1] < self.times[i]-when:
            return self.snapshots[i-1]
        return self.snapshots[i]

    def envelope(self, key, window, columns):
        """分段独立保留列首尾与极值，输出按原时序排列的折线段。"""
        segments, line, bucket = [], [], []
        col = None

        def flush():
            if bucket:
                indices = {0, len(bucket)-1, min(range(len(bucket)), key=lambda n: bucket[n][1]),
                           max(range(len(bucket)), key=lambda n: bucket[n][1])}
                line.extend(bucket[n] for n in sorted(indices))
                bucket.clear()

        start = max(0, bisect_left(self.times, window.start)-1)
        stop = min(len(self.times), bisect_left(self.times, window.end)+1)
        for i in range(start, stop):
            t = self.times[i]
            value = self.snapshots[i].reading(key)
            spans = self.spans[i]
            if (value is None or len(spans) != 1 or spans[0].end != t or
                    (i and spans[0].start > self.times[i-1])):
                flush()
                if line:
                    segments.append(line)
                line = []
                if value is None:
                    continue
            column = int(window.x(t, columns))
            if column != col:
                flush()
                col = column
            bucket.append((t, value))
        flush()
        if line:
            segments.append(line)
        return segments
