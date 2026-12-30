# -*- coding: utf-8 -*-
"""线程安全的图表数据收件箱。每路使用独立序号域，只合并完整快照。"""

from collections import Counter
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns
import sys

import numpy as np

from .frames import ordinal, owned


def footprint(value, borrowed=False):
    """按容器及数值缓冲实际大小计算保守额度，不接受可变的借用数组。"""
    if isinstance(value, np.ndarray):
        if value.dtype.hasobject or borrowed and value.flags.writeable:
            raise ValueError("借用数组必须只读且不包含 Python 对象")
        return max(sys.getsizeof(value), value.nbytes)
    if isinstance(value, dict):
        return sys.getsizeof(value) + sum(sys.getsizeof(k) + footprint(v, borrowed)
                                          for k, v in value.items())
    if isinstance(value, (tuple, list)):
        return sys.getsizeof(value) + sum(footprint(v, borrowed) for v in value)
    return sys.getsizeof(value)


def _retain(value):
    if isinstance(value, np.ndarray):
        return value
    if isinstance(value, dict):
        return {k: _retain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_retain(v) for v in value]
    return owned(value)


@dataclass(frozen=True, slots=True)
class Packet:
    sequence: int
    stamp: int
    received: int
    size: int
    generation: int
    payload: object
    release: object


class Inbox:
    """无 Qt 的收件顺序与背压控制，可通过显式时钟复现缺包。"""

    def __init__(self, *, mode="snapshot", max_batches=32, max_bytes=128 << 20,
                 max_gap_ms=200, first_sequence=None, clock=monotonic_ns):
        if mode not in ("snapshot", "append", "patch"):
            raise ValueError("mode 需要 snapshot、append 或 patch")
        self.mode = mode
        self._limit = ordinal(max_batches, "max_batches", 1)
        self._budget = ordinal(max_bytes, "max_bytes", 1)
        self._gap_ns = ordinal(max_gap_ms, "max_gap_ms", 1) * 1_000_000
        self._clock = clock
        self._counts = Counter()
        self._lock = Lock()
        self._closed = False
        self._queue = {}
        self._generation = 0
        self.reset(first_sequence)

    @property
    def byte_limit(self):
        return self._budget

    @staticmethod
    def release(items):
        """释放通知不能在锁内调用，宿主可安全提交下一份数据。"""
        for packet in items:
            if packet.release is not None:
                packet.release(packet.sequence)

    def reset(self, first_sequence=None, *, close=False):
        if first_sequence is not None:
            first_sequence = ordinal(first_sequence, "first_sequence")
        with self._lock:
            pending, self._queue = self._queue, {}
            self._counts["discarded"] += len(pending)
            self._missing_ranges = ()
            self._size = 0
            self._next = first_sequence
            self._last = None
            self._stamp = None
            self._gap_start = None
            self._blocked = False
            self._closed |= close
            self._generation += 1
            generation = self._generation
        self.release(pending.values())
        return generation

    def status(self):
        with self._lock:
            return dict(self._counts, pending=len(self._queue), bytes=self._size,
                        generation=self._generation, next=self._next, last=self._last,
                        sample_ns=self._stamp, resync=self._blocked, closed=self._closed,
                        missing_ranges=self._missing_ranges)

    def _reject(self, reason):
        self._counts["rejected"] += 1
        self._counts[reason] += 1
        return False

    def post(self, values, *, sequence, timestamp_ns=None, generation=None, release=None):
        """返回 False 时所有权仍在调用方。传 release 表示借用只读数据。"""
        seq = ordinal(sequence, "sequence")
        with self._lock:
            generation = self._generation if generation is None else generation
        received = self._clock()
        stamp = received if timestamp_ns is None else ordinal(timestamp_ns, "timestamp_ns")
        if release is not None and not callable(release):
            raise TypeError("release 需要接收序号的回调")
        size = footprint(values, release is not None)
        if size > self._budget:
            with self._lock:
                return self._reject("overBudget")
        payload = owned(values) if release is None else _retain(values)
        size = max(size, footprint(payload))
        packet = Packet(seq, stamp, received, size, generation, payload, release)
        old = {}
        with self._lock:
            if self._closed or generation != self._generation:
                return self._reject("obsolete")
            if self._blocked:
                return self._reject("awaitingSnapshot")
            if seq in self._queue or (self._next is not None and seq < self._next):
                return self._reject("duplicate")
            if self.mode == "snapshot":
                if size > self._budget:
                    return self._reject("overBudget")
                if self._queue and seq < max(self._queue):
                    return self._reject("obsolete")
                if self._stamp is not None and stamp < self._stamp:
                    return self._reject("staleTime")
                if self._queue and stamp < next(iter(self._queue.values())).stamp:
                    return self._reject("staleTime")
                self._counts["merged"] += len(self._queue)
                old, self._queue = self._queue, {}
                self._size = 0
            elif len(self._queue) >= self._limit or self._size + size > self._budget:
                return self._reject("overBudget")
            if self._next is None:
                self._next = seq
            self._queue[seq] = packet
            self._size += size
            self._counts["accepted"] += 1
            if self.mode != "snapshot" and self._next not in self._queue and self._gap_start is None:
                self._gap_start = received
        self.release(old.values())
        return True

    def drain(self):
        """取出当前全部连续包。错序缺号限时等待，超时后等待新快照。"""
        current = self._clock()
        retired = []
        ready = []
        with self._lock:
            if self._queue and self.mode == "snapshot":
                self._next = max(self._queue)
            while self._next in self._queue:
                packet = self._queue.pop(self._next)
                self._size -= packet.size
                ready.append(packet)
                self._last, self._stamp = packet.sequence, packet.stamp
                self._next += 1
                self._gap_start = None
            self._counts["dequeued"] += len(ready)
            if self._queue:
                if self._gap_start is None:
                    self._gap_start = min(p.received for p in self._queue.values())
                if current - self._gap_start >= self._gap_ns:
                    self._blocked = True
                    # 只记录本次等待区间的缺口，左闭右开。区间数不会超过本路容量。
                    gaps = []
                    expected = self._next
                    for seq in sorted(self._queue):
                        if seq > expected:
                            gaps.append((expected,seq))
                        expected = seq+1
                    self._missing_ranges = tuple(gaps)
                    self._counts["missing"] += sum(b-a for a,b in gaps)
                    self._counts["discarded"] += len(self._queue)
                    retired = list(self._queue.values())
                    self._queue.clear()
                    self._size = 0
        self.release(retired)
        return ready

    def block(self):
        with self._lock:
            self._blocked = True
            self._counts["invalid"] += 1
            retired, self._queue = self._queue, {}
            self._counts["discarded"] += len(retired)
            self._size = 0
        self.release(retired.values())
