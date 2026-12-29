# -*- coding: utf-8 -*-
"""按原始点逐个投影检查像素桶，按完整输入历史检查环形缓冲的分批等价性。"""

from itertools import pairwise
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


import numpy as np

from InstructionX_UIKit.charts.sampling import (
    bucket_sample, column_aggregate, sample_entries, sample_indices,
)
from InstructionX_UIKit.charts.stream import RingBuffer


def projected_columns(length, width):
    # 从点找列，不调用生产代码按列反推取值范围的函数。
    groups = [[] for _ in range(width)]
    for index in range(length):
        groups[index * width // length].append(index)
    return groups


class ChartContracts(unittest.TestCase):
    def test_projection(self):
        """并列极值取首项，凸起和凹陷按原顺序出现，聚合的列和自定义横坐标一致。"""
        for length in (*range(3, 20), 64, 65, 127, 128, 257, 2049):
            widths = sorted({2, length - 1, length // 2, length // 3, 7, 33})
            x = [i * i + 0.5 for i in range(length)]
            values = np.arange(length * 2, dtype=np.float64)
            waves = (np.ones(length), (values % 7)[::-2], ((values ** 2) % 17)[::2])
            for kind, y in enumerate(waves):
                for width in widths:
                    if not 2 <= width < length:
                        continue
                    with self.subTest(length=length, width=width, kind=kind):
                        self.check_projection(x, y, width)

    def check_projection(self, x, y, width):
        groups = projected_columns(len(y), width)
        extrema = set()
        for group in groups:
            extrema.add(min(group, key=y.__getitem__))
            extrema.add(max(group, key=y.__getitem__))
        indices = sorted(extrema | {0, len(y) - 1})
        self.assertEqual(sample_indices(y, width).tolist(), indices)
        points = [(x[i], y[i]) for i in sorted(extrema)]
        self.assertEqual(bucket_sample(y, width, x), (points, len(points)))
        self.assertEqual(sample_entries(y, width, x_values=x), (points, True))
        self.assertEqual(sample_entries(list(zip(x, y)), width), (points, True))
        self.assertEqual(sample_entries(y, len(y), buckets=width), (None, False))

        columns, used = column_aggregate(y, width, x)
        self.assertTrue(used)
        self.assertEqual(len(columns), width)
        self.assertEqual(sum(item["count"] for item in columns), len(y))
        for item, group in zip(columns, groups, strict=True):
            data = [float(y[i]) for i in group]
            mid = group[(len(group) - 1) // 2]
            self.assertEqual((item["index"], item["x"]), (mid, x[mid]))
            self.assertEqual((item["min"], item["max"]), (min(data), max(data)))
            self.assertEqual(item["count"], len(data))
            self.assertAlmostEqual(item["value"], sum(data) / len(data))

    def test_every_partition(self):
        """枚举同一段八点输入的所有切分，每批都验证丢点计数、尾部读取和副本隔离。"""
        values = [-1, 3, 0, 0, 9, -10, 4, 2]
        for cap in (1, 2, 3, 5, 8, 9):
            for mask in range(1 << (len(values) - 1)):
                cuts = [i + 1 for i in range(len(values) - 1) if mask & (1 << i)]
                with self.subTest(cap=cap, cuts=cuts):
                    ring = RingBuffer(cap)
                    self.assertIsNone(ring.read())
                    snapshots = []
                    for start, stop in pairwise([0, *cuts, len(values)]):
                        batch = np.array(values[start:stop], dtype=np.float64)
                        self.assertEqual(ring.write(batch), min(stop - start, cap))
                        batch[:] = 999
                        self.assertEqual(ring.write([]), 0)
                        expected = values[:stop][-cap:]
                        self.assertEqual((len(ring), ring.total_written, ring.dropped),
                                         (len(expected), stop, stop - len(expected)))
                        self.assertEqual(list(ring.read()), expected)
                        self.assertEqual(list(ring.read(2)), expected[-2:])
                        self.assertIsNone(ring.read(0))
                        copy = ring.read()
                        copy[0] = -999
                        snapshots.append((ring.read(cap + 1), expected))
                    ring.clear()
                    self.assertIsNone(ring.read())
                    self.assertEqual((ring.total_written, ring.dropped),
                                     (len(values), max(0, len(values) - cap)))
                    ring.write([10])
                    self.assertEqual(list(ring.read()), [10])
                    self.assertEqual(ring.total_written, len(values) + 1)
                    self.assertEqual(ring.dropped, max(0, len(values) - cap))
                    for old, expected in snapshots:
                        self.assertEqual(list(old), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
