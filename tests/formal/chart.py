# -*- coding: utf-8 -*-
"""逐列尖峰定位。以真实聚合结果的计数和峰值位置回读列边界，不在适配器重写分桶公式。"""

import numpy as np

from InstructionX_UIKit.charts.sampling import column_aggregate, sample_indices
from tests.formal.protocol import Scenario


def samples():
    yield Scenario("空白到窄视口再拉宽，保留无压缩路径", [
        [0, 0, 0, 0], [1, 1, 0, 0], [7, 0, 0, 1], [7, 1, 0, 2],
        [7, 2, 0, 3], [7, 6, 1, 2], [7, 7, 2, 4], [7, 8, 3, 5],
    ])
    yield Scenario("整除分界左右和末端", [
        [50, 22, 10, 24], [50, 22, 11, 25], [50, 22, 11, 26], [50, 22, 21, 49],
    ])
    yield Scenario("二十万样本中尖峰跨列", [
        [200000, 300, 0, 666], [200000, 300, 1, 667], [200000, 300, 1, 1333],
        [200000, 300, 2, 1334], [200000, 300, 299, 199998],
    ])
    yield Scenario("百万级长桶与常规视口", [
        [1000003, 3, 1, 500000], [1000003, 1920, 958, 500001],
        [1000003, 1920, 1919, 1000002],
    ])


def observe(events):
    trace = []
    for n, m, c, i in events:
        values = np.zeros(n, dtype=np.float64)
        if n:
            values[i] = 1
        columns, used = column_aggregate(values, m)
        indices = sample_indices(values, m)
        if not used:
            assert columns is None and np.array_equal(indices, np.arange(n))
            trace.append([0, len(indices)])
            continue
        assert len(columns) == m
        assert indices[0] == 0 and indices[-1] == n-1 and i in indices
        assert np.all(indices[1:] > indices[:-1])
        spike, = (j for j, col in enumerate(columns) if col["max"] == 1)
        left = sum(col["count"] for col in columns[:c])
        picked = columns[c]
        trace.append([1, left, left + picked["count"], picked["index"], spike])
        assert sum(col["count"] for col in columns) == n
    return trace


def violation(observed):
    for row in observed:
        if row[0]:
            _, lo, hi, mid, _ = row
            assert lo <= mid < hi
    return ""
