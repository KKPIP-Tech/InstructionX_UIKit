# -*- coding: utf-8 -*-
"""大体数据首拖索引的批次边界、步长和取消。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")



from threading import Event
from unittest.mock import patch

import numpy as np
from InstructionX_UIKit.medical._render import block_index as blocks


def reference(data):
    """每块独立在原数组取闭合邻域，不与批处理共享切片逻辑。"""
    edge = blocks.edge_for(data)
    shape = blocks.shape_for(data)
    result = np.empty((*shape, 2), data.dtype)
    for pos in np.ndindex(shape):
        region = tuple(slice(max(0, i*edge-1), (i+1)*edge+1) for i in pos)
        result[pos] = data[region].min(), data[region].max()
    return result


rng = np.random.default_rng(7358)
for dtype, shape in ((np.int16, (129, 104, 87)), (np.float32, (145, 108, 103)),
                     (np.uint8, (128, 112, 80)), (np.uint16, (160, 97, 80)),
                     (np.int8, (17, 264, 239)), (np.int16, (1, 1024, 1025))):
    values = rng.integers(1, 68, shape).astype(dtype)
    edge = blocks.edge_for(values)
    values[edge-1::edge, 0, 0] = 0
    values[edge::edge, -1, -1] = 126
    for data in (values, values[::-1, ::-1, :].swapaxes(0, 2)):
        expected = reference(data)
        plane = data[0].nbytes
        for batch in (1, 2, 3, 8, 16):
            with patch.object(blocks, "_BATCH_BYTES", plane*batch):
                actual = blocks.build(data, Event())
                assert not actual.flags.writeable and actual.dtype == data.dtype
                np.testing.assert_array_equal(expected, actual)
print("通过 单层与非整块、相邻批次、负步长、非连续数组、整数和浮点的完整邻域对照")


class Cancel:
    checks = 0

    def is_set(self):
        self.checks += 1
        return self.checks >= 3


a = np.zeros((127, 100, 101), np.float32)
cancel = Cancel()
assert blocks.build(a, cancel) is None and cancel.checks == 3
for v in (np.nan, np.inf, -np.inf):
    a[-1, 0, 0] = v
    assert blocks.build(a, Event()) is None
print("通过 批次间取消或遇到非有限体素时不发布部分索引")
