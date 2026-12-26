# -*- coding: utf-8 -*-
"""分块信号的有界接收、源点检索和按设备列保峰。"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from threading import Lock

import numpy as np

from .models import Channel, SignalBlock, SignalWindow

SECOND = 1_000_000_000


@dataclass(frozen=True, slots=True)
class Sample:
    """保留失效原因与原始样本身份。数值为空不等于样本为零。"""

    channel: Channel
    sequence: int
    time_ns: int
    raw: float
    value: float | None
    quality: int
    segment: str
    revision: int


class SignalRing:
    """单路与多路异频块可以交错入队。每个通道独立校验序号与时间。"""

    def __init__(self, token, *, capacity, duration_ns, max_bytes):
        if min(capacity, duration_ns, max_bytes) <= 0:
            raise ValueError("ring.capacity")
        self.token = token
        self.capacity, self.duration_ns, self.max_bytes = capacity, duration_ns, max_bytes
        self._guard = Lock()
        self._blocks = deque()
        self._heads = {}
        self._last = self._seen = self._bytes = self._end = 0
        self._closed = False
        self._loss = dict(rejected=0, evicted=0, overflow=0, missing=0)

    def close(self):
        with self._guard:
            self._closed = True
            self._blocks.clear()
            self._heads.clear()
            self._bytes = 0

    def stop(self):
        with self._guard:
            self._closed = True

    def submit(self, block, now_ns):
        n = block.raw.nbytes + block.quality.nbytes + (block.times_ns.nbytes if block.times_ns is not None else 0)
        with self._guard:
            if self._closed or self.token != block.token or n > self.max_bytes:
                self._loss["rejected"] += 1
                return False
            missing = 0
            end = block.end_ns
            for c in block.channels:
                prev = self._heads.get(c.key)
                if prev is None:
                    continue
                seq, edge, part, _, _ = prev
                if block.first_ns < edge-1 or (block.segment == part and block.first_seq < seq):
                    self._loss["rejected"] += 1
                    return False
                if block.segment == part:
                    missing += block.first_seq - seq
            if len(self._heads) + sum(c.key not in self._heads for c in block.channels) > 1024:
                self._loss["rejected"] += 1
                return False
            self._loss["missing"] += missing
            stamp = block.time_ns(block.end_seq-1)
            for c in block.channels:
                self._heads[c.key] = (block.end_seq, end, block.segment, now_ns, stamp)
            self._last += 1
            self._blocks.append((self._last, block, n))
            self._bytes += n
            self._end = max(end, self._end) if self._last > 1 else end
            while self._blocks and (len(self._blocks) > self.capacity or self._bytes > self.max_bytes
                                    or self._blocks[0][1].end_ns <= self._end - self.duration_ns):
                serial, _, weight = self._blocks.popleft()
                self._bytes -= weight
                self._loss["overflow" if serial > self._seen else "evicted"] += 1
            return True

    def status(self):
        with self._guard:
            return self._last, dict(self._heads), dict(self._loss, blocks=len(self._blocks), bytes=self._bytes)

    def snapshot(self):
        with self._guard:
            self._seen = self._last
            blocks = tuple(b for _, b, _ in self._blocks)
            serial = self._seen
        return serial, SignalWindow(blocks) if blocks else None


def envelope(times, values, span, width):
    """每个非空物理列保留首末和极值的原始位置，按时间去重。"""
    if len(times) < 2 or len(times) <= width:
        return np.arange(len(times))
    left, right = span
    bucket = np.floor((times-left) * (width / (right-left))).astype(np.int64)
    starts = np.r_[0, np.flatnonzero(np.diff(bucket)) + 1]
    ends = np.r_[starts[1:], len(times)]
    if len(starts) == len(times):
        return starts
    low = np.minimum.reduceat(values, starts)
    high = np.maximum.reduceat(values, starts)
    sizes = ends - starts
    candidates = np.flatnonzero((values == np.repeat(low, sizes)) | (values == np.repeat(high, sizes)))
    # 在恒定区间只需保留首尾。重复极值取第一次，防止平台线恢复成全部原点。
    selected = [starts, ends - 1]
    groups = np.searchsorted(starts, candidates, side="right") - 1
    for target in (low, high):
        use = values[candidates] == target[groups]
        ids = groups[use]
        selected.append(candidates[use][np.r_[True, ids[1:] != ids[:-1]]])
    return np.unique(np.concatenate(selected))


class Trace:
    """单通道的源索引。断裂按编号、时间、显式分段、校准及有效位共同确定。"""

    def __init__(self, entries):
        entries = sorted(entries, key=lambda item: item[0].first_ns)
        self.entries = entries
        self.channel = entries[-1][0].channels[entries[-1][1]]
        self.rate = entries[-1][0].rate
        self.end = entries[-1][0].end_ns
        self.offsets = np.cumsum([0] + [len(b.raw) for b, _ in entries])
        self.times = np.concatenate([b.timestamps() for b, _ in entries])
        if np.any(np.diff(self.times) <= 0):
            raise ValueError("sample.overlap")
        self.raw = np.concatenate([b.raw[:, j] for b, j in entries])
        self.quality = np.concatenate([b.quality[:, j] for b, j in entries])
        self.values = self.raw.astype(float)
        self.valid = self.quality == 0
        breaks = np.zeros(len(self.times), dtype=bool)
        breaks[0] = True
        previous = None
        for n, (b, j) in enumerate(entries):
            c = b.channels[j]
            start, stop = self.offsets[n:n+2]
            if c.scale is not None:
                self.values[start:stop] = c.physical(self.values[start:stop])
            if previous:
                p, prior = previous
                breaks[start] = (p.segment != b.segment or p.end_seq != b.first_seq
                                 or abs(p.end_ns - b.first_ns) > 1 or prior != c or b.rate != p.rate)
            if b.times_ns is not None:
                breaks[start+1:stop] |= np.diff(b.times_ns) > 1.5 * SECOND / float(b.rate)
            previous = b, c
        breaks[1:] |= self.valid[1:] != self.valid[:-1]
        starts = np.flatnonzero(breaks)
        self.runs = [(int(i), int(j)) for i, j in zip(starts, [*starts[1:], len(self.times)]) if self.valid[i]]
        self.scale = float(np.max(np.abs(self.values[self.valid]), initial=0.)) or 1.

    def index_at(self, stamp):
        i = int(np.searchsorted(self.times, stamp))
        if i == len(self.times) or i > 0 and stamp - int(self.times[i-1]) <= int(self.times[i]) - stamp:
            i -= 1
        return i

    def sample(self, index):
        if not 0 <= index < len(self.times):
            raise IndexError(index)
        n = int(np.searchsorted(self.offsets, index, side="right")) - 1
        b, j = self.entries[n]
        channel = b.channels[j]
        offset = int(index - self.offsets[n])
        raw = b.raw[offset, j].item()
        value = channel.physical(raw) if self.valid[index] else None
        return Sample(channel, b.first_seq + offset, int(self.times[index]), raw, value,
                      int(self.quality[index]), b.segment, b.revision)

    def sample_at(self, stamp):
        i = self.index_at(stamp)
        point = self.sample(i)
        n = int(np.searchsorted(self.offsets, i, side="right")) - 1
        if abs(point.time_ns-stamp) > .5001 * SECOND / float(self.entries[n][0].rate):
            return None
        return point

    def range_indices(self, span):
        return tuple(map(int, np.searchsorted(self.times, span)))

    def sample_bounds(self, span):
        a, b = self.range_indices(span)
        if a < b:
            return self.sample(a).sequence, self.sample(b-1).sequence
        return None

    def continuous(self, start, stop):
        return any(i <= start <= stop < j for i, j in self.runs)

    def spans(self, span, width):
        start, stop = self.range_indices(span)
        for a, b in self.runs:
            i, j = max(a, start), min(b, stop)
            if i < j:
                ids = envelope(self.times[i:j], self.values[i:j], span, max(1, width))
                yield ids + i

    def gaps(self, span):
        start, stop = span
        previous = start
        for a, b in self.runs:
            first = int(self.times[a])
            n = int(np.searchsorted(self.offsets, b-1, side="right")) - 1
            end = int(self.times[b-1]) + round(SECOND / self.entries[n][0].rate)
            if end <= start:
                continue
            if first >= stop:
                break
            if first > previous + 1:
                yield previous, first
            previous = max(previous, end)
        if previous < stop - 1:
            yield previous, stop


class _Column:
    """复用当前窗口的原始块，卡尺仍可按原序号、段与修订号查回来源。"""

    __slots__ = "blocks", "column"

    def __init__(self, blocks, column):
        self.blocks = blocks
        self.column = column

    def __len__(self):
        return len(self.blocks)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return _Column(self.blocks[index], self.column)
        return self.blocks[index], self.column


class _AlignedTrace(Trace):
    def __init__(self, blocks, column, times, offsets, raw, quality):
        self.entries = _Column(blocks, column)
        self.channel = blocks[-1].channels[column]
        self.rate = blocks[-1].rate
        self.end = blocks[-1].end_ns
        self.offsets, self.times = offsets, times
        self.raw, self.quality = raw, quality
        self.valid = self.quality == 0
        self.values = self.raw.astype(float)
        if self.channel.scale is not None:
            self.values -= self.channel.zero
            self.values *= self.channel.scale
        if self.valid.all():
            self.runs = [(0, len(times))]
            self.scale = float(max(abs(self.values.min()), abs(self.values.max()))) or 1.
        else:
            edges = np.flatnonzero(np.diff(self.valid, prepend=False, append=False))
            self.runs = [(int(i), int(j)) for i, j in edges.reshape(-1, 2)]
            self.scale = float(np.max(np.abs(self.values[self.valid]), initial=0.)) or 1.


    def sample_bounds(self, span):
        a, b = self.range_indices(span)
        first = self.entries.blocks[0].first_seq
        return (first+a, first+b-1) if a < b else None

    def range_indices(self, span):
        if span[0] <= self.entries.blocks[0].first_ns and span[1] >= self.end:
            return 0, len(self.times)
        return super().range_indices(span)

    def gaps(self, span):
        if (self.runs == [(0, len(self.times))] and self.entries.blocks[0].first_ns <= span[0]
                and self.end >= span[1]):
            return iter(())
        return super().gaps(span)


def _reuse(blocks, previous, length):
    """只重用同一批不可变块。相同序号、时间或修订号本身不能证明是同一个来源。"""
    trace = next(iter(previous.values()), None) if previous else None
    if not isinstance(trace, _AlignedTrace):
        return 0, None
    old = trace.entries.blocks
    retained = (old[-1].end_seq - blocks[0].first_seq) // length
    if (retained <= 0 or retained > min(len(blocks), len(old)) or len(old[0].raw) != length
            or len(trace.raw) != len(old)*length
            or any(a is not b for a, b in zip(blocks, old[-retained:]))):
        return 0, None
    return retained, trace


def aligned_traces(window, previous=None):
    """同步等长块只拼接一次二维数组。时间、标定、段或序号跳变仍逐路处理。"""
    if window is None:
        return {}
    blocks = window.blocks
    first = blocks[0]
    length = len(first.raw)
    step, remainder = divmod(SECOND * first.rate.denominator, first.rate.numerator)
    stride = step * length
    if (remainder or first.times_ns is not None or len(blocks) < 2 or
            first.first_ns < np.iinfo(np.int64).min or
            max(0, first.first_ns) + stride*len(blocks) > np.iinfo(np.int64).max):
        return traces(window)
    retained, prev = _reuse(blocks, previous, length)
    seq = first.first_seq + retained*length
    stamp = first.first_ns + retained*stride
    for b in blocks[retained:]:
        if (b.channels != first.channels or b.first_seq != seq or b.first_ns != stamp or
                len(b.raw) != length or b.rate != first.rate or b.times_ns is not None or b.segment != first.segment):
            return traces(window)
        seq += length
        stamp += stride
    if prev is not None and len(blocks)-retained <= 32 and prev.raw.dtype == first.raw.dtype and all(
            b.raw.dtype == first.raw.dtype for b in blocks[retained:]):
        # 复制保留部分到新数组，而不写回前一帧。冻结、信号监听和外部采样引用各自独立。
        n = retained*length
        tail = blocks[retained:]
        raw = np.empty((len(first.channels), length*len(blocks)), dtype=first.raw.dtype)
        quality = np.empty_like(raw, dtype=np.uint16)
        for j, c in enumerate(first.channels):
            prior = previous[c.key]
            raw[j, :n] = prior.raw[-n:]
            quality[j, :n] = prior.quality[-n:]
        for b in tail:
            raw[:, n:n+length] = b.raw.T
            quality[:, n:n+length] = b.quality.T
            n += length
    else:
        raw = np.concatenate([b.raw for b in blocks]).T.copy()
        quality = np.concatenate([b.quality for b in blocks]).T.copy()
    times = first.first_ns + np.arange(len(blocks)*length, dtype=np.int64)*step
    offsets = np.arange(len(blocks)+1, dtype=np.int64)*length
    return {c.key: _AlignedTrace(blocks, j, times, offsets, raw[j], quality[j])
            for j, c in enumerate(first.channels)}


def traces(window):
    if window is None:
        return {}
    columns = {}
    for block in window.blocks:
        for j, c in enumerate(block.channels):
            columns.setdefault(c.key, []).append((block, j))
    return {key: Trace(entries) for key, entries in columns.items()}
