# -*- coding: utf-8 -*-
"""采样极值下标去重保持语义，避免高成本通用 unique 管线。"""

import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from InstructionX_UIKit.charts.sampling import sample_indices

_FAILURES = []


def check(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


@check("像素列整数边界与独立算出的每列极值严格一致")
def _():
    rng = np.random.default_rng(18)
    for count, buckets in ((50, 22), (100, 44), (1536, 700), (12000, 481)):
        for values in (np.arange(count), rng.normal(size=count)):
            expected = {0, count - 1}
            for column in range(buckets):
                start = -(-column * count // buckets)
                end = -(-(column + 1) * count // buckets)
                bucket = values[start:end]
                expected.update((start + int(bucket.argmin()), start + int(bucket.argmax())))
            actual = sample_indices(values, buckets)
            assert actual.tolist() == sorted(expected), (count, buckets)


@check("极值下标与通用 unique 一致但不调用高成本接口")
def _():
    rng = np.random.default_rng(20261116)
    values = np.sin(np.arange(20000) / 700) + rng.normal(0, 0.015, 20000)
    buckets = 127
    expected = sample_indices(values, buckets)
    original_unique, original_union = np.unique, np.union1d

    def forbidden_unique(*args, **kwargs):
        if args[0].ndim > 1:
            raise AssertionError("采样去重不应调用 np.unique")
        return original_unique(*args, **kwargs)

    def forbidden_union(*args, **kwargs):
        raise AssertionError("端点合并不应调用 np.union1d")

    np.unique = forbidden_unique
    np.union1d = forbidden_union
    try:
        actual = sample_indices(values, buckets)
    finally:
        np.unique, np.union1d = original_unique, original_union
    assert np.array_equal(actual, expected), (actual[:20], expected[:20])


@check("首尾端点按原始顺序保留且下标严格递增")
def _():
    values = np.zeros(64, dtype=np.float64)
    values[1::4] = -10.0
    values[2::4] = 10.0
    actual = sample_indices(values, 4)
    assert actual[0] == 0, f"首点被放到了错误位置: {actual.tolist()}"
    assert actual[-1] == len(values) - 1, f"末点未保留: {actual.tolist()}"
    assert np.all(actual[1:] > actual[:-1]), f"采样下标不是严格递增: {actual.tolist()}"
    expected = np.array([0, 1, 2, 17, 18, 33, 34], dtype=np.int64)
    assert np.array_equal(actual[:7], expected), actual[:7]


@check("相同数据形状复用采样索引计划且逐项一致")
def _():
    from InstructionX_UIKit.charts import sampling
    cache = getattr(sampling, "_SAMPLE_PLAN_CACHE", None)
    if cache is not None:
        cache.clear()
    values = np.sin(np.arange(777) / 31)
    expected = sample_indices(values, 77)
    original_arange = np.arange
    calls = []

    def counted(*args, **kwargs):
        calls.append(args)
        return original_arange(*args, **kwargs)

    np.arange = counted
    try:
        actual = sample_indices(values, 77)
    finally:
        np.arange = original_arange
    assert not calls, f"相同形状仍重建索引计划: {len(calls)} 次 arange"
    assert np.array_equal(actual, expected)


@check("大桶、跨批边界和只读跨步输入按原始次序保留首个极值")
def _():
    from InstructionX_UIKit.charts import sampling
    from InstructionX_UIKit.charts.data import NumericBuffer

    rng = np.random.default_rng(196)
    for n, buckets in ((3, 2), (77, 76), (2000, 326), (20000, 1000),
                       (20000, 1196), (260003, 5), (500000, 7), (1500000, 1328)):
        data = rng.normal(size=n)
        data[::31] = 0
        data[::53] = -0.0
        data[0] = data[-1] = np.nan
        data.setflags(write=False)
        for x in (data, data[::-1], data[1::3], np.zeros(n),
                  np.resize([1., -2., np.inf, -np.inf, np.nan, np.nan], n)):
            if len(x) <= buckets:
                continue
            expected = set()
            if np.isfinite(x[0]):
                expected.add(0)
            if np.isfinite(x[-1]):
                expected.add(len(x) - 1)
            for k in range(buckets):
                start = -(-k * len(x) // buckets)
                end = -(-(k + 1) * len(x) // buckets)
                column = x[start:end]
                expected.add(start + int(column.argmin()))
                expected.add(start + int(column.argmax()))
            actual = sample_indices(NumericBuffer(x), buckets)
            assert actual.dtype == np.int64 and actual.tolist() == sorted(expected)
            assert len(sampling._SAMPLE_PLAN_CACHE) <= sampling._SAMPLE_PLAN_CACHE_MAX
            plan = sampling._sample_plan(len(x), buckets)
            assert sum(col.size + start.size for _, col, start in plan) == 2 * buckets
            assert all(col.ndim == start.ndim == 1 for _, col, start in plan)


if __name__ == "__main__":
    raise SystemExit(1 if _FAILURES else 0)
