# -*- coding: utf-8 -*-
"""用生产环形缓冲测试拆包、连续清空、窗口环绕及副本独立性。"""

from InstructionX_UIKit.charts.stream import RingBuffer
from tests.formal.protocol import Scenario


def samples():
    yield Scenario("刚好满后清空再读写", [[3], [1, 5, 4, 2], [2], [3, 1], [1, 9], [2], [2]])
    yield Scenario("超长批次紧接空批次", [[2], [1, 1], [1, 8, 0, 8, 3], [1], [3, 1], [3, 0], [3, 9]])
    yield Scenario("环绕多次及部分读取", [[5], [1, 9, 2], [1, 3, 6, 0, 0], [3, 4],
                                  [1, 4, 2, 1], [3, 5], [2], [1, 0, 9, 8, 8, 8, 5, 7]])
    yield Scenario("单点窗口和重复值", [[1], [1], [2], [1, 9], [1, 9], [2], [1, 9, 9], [3, 0]])


def observe(events):
    cap, = events[0]
    ring = RingBuffer(cap)
    trace, snapshots = [], []
    for event in [None, *events[1:]]:
        wrote = limit = 0
        match event:
            case None:
                assert ring.capacity == cap
            case [1, *values]:
                wrote = ring.write(values)
                values[:] = [-1] * len(values)
                limit = cap
            case [2]:
                assert ring.clear() is None
                limit = cap
            case [3, limit]:
                pass
            case _:
                raise ValueError(f"未知环形缓冲事件 {event}")
        copy = ring.read(limit)
        if copy is None:
            assert not len(ring) or not limit
            values = []
        else:
            values = [int(v) for v in copy]
            assert len(values) == min(len(ring), limit)
            assert list(copy) == values
            snapshots.append((copy, values))
        trace.append([ring.total_written, ring.dropped, len(ring), wrote, *values])
    for snapshot, before in snapshots:
        assert list(snapshot) == before
    return trace


def violation(observed):
    removed = 0
    previous_total = previous_lost = previous_size = 0
    for total, lost, size, _, *values in observed:
        if previous_size and not size and previous_total == total:
            removed += previous_size
        assert total == lost + removed + size
        assert total >= previous_total and lost >= previous_lost and len(values) <= size
        previous_total, previous_lost, previous_size = total, lost, size
    return ""
