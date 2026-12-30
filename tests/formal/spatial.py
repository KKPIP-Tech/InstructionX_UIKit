# -*- coding: utf-8 -*-
"""沿现有演示分块入口回读页内行号，再单独由 CloudBlock 处理坏点和非连续编号。"""

import numpy as np

from InstructionX_UIKit.spatial.model import CloudBlock
from demo.pages.spatial_data import _blocks
from tests.formal.protocol import Scenario


def samples():
    yield Scenario("只有一页", [[0, 65536, 123, 64], [0, 65536, 65536, 65535]])
    yield Scenario("跨页及最后一行", [[0, 65536, 65539, i] for i in (0, 65535, 65536, 65537, 65538)])
    for explicit in (0, 1):
        yield Scenario("非连续源编号" if explicit else "自动连续行号",
                       [[1, 9000001, 8, explicit, bad, channel, 8 * 10**9]
                        for bad, channel in ((9, 9), (2, 9), (3, 5), (6, 6), (9, 0))])


def page(n, row):
    rows = np.arange(n)
    points = np.column_stack((rows / 8 + 900000, -rows, rows % 11))
    # 由实际分块的标签找目标行，不用待检的整除、取余计算预期位置。
    for block in _blocks("站", points, {"label": rows}):
        found = np.flatnonzero(block.label == row)
        if len(found):
            local = int(found.item())
            np.testing.assert_array_equal(block.world_xyz()[local], points[row])
            return [0, block.source_offset, local, len(block.xyz), block.source_id(local)]
    raise AssertionError("目标点丢失")


def filtered(base, n, explicit, bad, channel, origin):
    i = np.arange(n, dtype=np.int64)
    xyz = np.column_stack(((origin+i-3)/8, -origin/8 + i/4, i % 7))
    labels = base + 3*(n-i) if explicit else None
    intensity = i / 8
    if bad < n:
        xyz[bad, 1] = np.nan
    if channel < n:
        intensity[channel] = np.inf
    cloud = CloudBlock.from_xyz("块", xyz, origin=(origin/8, -origin/8, 0), source_ids=labels,
                                source_offset=base, label=i, intensity=intensity)
    keep = [k for k in range(n) if k not in (bad, channel)]
    assert list(cloud.label) == keep and len(keep) + cloud.invalid_count == n
    np.testing.assert_array_equal(cloud.intensity, intensity[keep])
    world = cloud.world_xyz()
    np.testing.assert_array_equal(world, xyz[keep])
    for index in (-1, len(world)):
        try:
            cloud.source_id(index)
        except IndexError:
            pass
        else:
            raise AssertionError("访问了无效点行")
    row = [1, len(world), cloud.invalid_count]
    for local, coordinate in enumerate(world):
        row.extend([cloud.source_id(local), int(coordinate[0]*8)])
    return row


def observe(events):
    trace = []
    for event in events:
        match event:
            case [0, 65536, n, i]:
                trace.append(page(n, i))
            case [1, base, n, explicit, bad, channel, origin]:
                trace.append(filtered(base, n, explicit, bad, channel, origin))
            case _:
                raise ValueError(f"未知点云请求 {event}")
    return trace


def violation(observed):
    for row in observed:
        if row[0] == 0:
            _, start, offset, size, index = row
            assert start + offset == index and offset < size <= 65536
        else:
            assert row[1] * 2 == len(row)-3
    return ""
