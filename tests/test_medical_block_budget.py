# -*- coding: utf-8 -*-
"""体素分块随尺寸自动选择粒度，预算不足时不截断原始体。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import numpy as np
from threading import Event
from unittest.mock import patch

from InstructionX_UIKit.medical._render import block_index as blocks

for n, edge in ((512, 8), (896, 16), (1024, 16), (2048, None)):
    a = np.broadcast_to(np.int16(1), (n,)*3)
    shape = blocks.shape_for(a)
    if not edge:
        assert shape is None
    else:
        assert blocks.edge_for(a) == edge and shape == (n//edge,)*3
        assert np.prod(shape)*4 <= blocks.MAX_BYTES

a = np.random.default_rng(147).integers(-32768, 32768, (115, 107, 97), dtype=np.int16)
with patch.object(blocks, "MAX_BYTES", 2048):
    assert blocks.edge_for(a) == 16
    bounds = blocks.build(a, Event())
    for pos in np.ndindex(bounds.shape[:3]):
        region = a[tuple(slice(max(0, n*16-1), (n+1)*16+1) for n in pos)]
        assert tuple(bounds[pos]) == (region.min(), region.max())
print("通过 细块、粗块和超限降级，非整块边界均保留插值相邻体素")
