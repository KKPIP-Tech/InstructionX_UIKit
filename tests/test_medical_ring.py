# -*- coding: utf-8 -*-
"""异频波形、质量断点、冻结覆盖与物理列有序保峰。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import numpy as np
from InstructionX_UIKit.medical import Channel, SignalBlock, SourceToken, SignalWindow
from InstructionX_UIKit.medical._signals import SignalRing, traces, envelope

t = SourceToken("s", 2)
c = (Channel("x", "mV", .1), Channel("y", "mV", .1))
values = np.zeros((1000, 2))
values[33:35, 0] = (100., -10.)
values[350:500, 1] = np.nan
block = SignalBlock(t, c, values, 1000)
other = SignalBlock(t, (Channel("z"),), np.arange(5), 5)
ring = SignalRing(t, capacity=2, duration_ns=4_000_000_000, max_bytes=100000)
assert ring.submit(block, 10) and ring.submit(other, 11)
assert not ring.submit(block, 12)
_, window = ring.snapshot()
series = traces(window)
x, y, z = series.values()
s = (0, 1_000_000_000)
assert [*x.spans(s, 1)][0].tolist() == [0, 33, 34, 999]
assert list(y.gaps(s)) == [(350_000_000, 500_000_000)]
assert list(x.gaps(s)) == []
assert x.sample_at(33_000_000).value == 10.
assert not y.continuous(20, 600) and x.continuous(20, 600)
assert y.sample_at(400_000_000).quality and z.sample_at(0).value is None
for i in range(1, 5):
    assert ring.submit(SignalBlock(t, c, values, 1000, i*1000, i*1_000_000_000), i+12)
loss = ring.status()[2]
assert loss['evicted'] == 2 and loss['overflow'] == 2 and loss["blocks"] == 2
assert x.sample(33).value == 10. and window.start_ns == 0
ring.close()
assert not ring.submit(block, 28) and not ring.status()[2]["bytes"]

rng = np.random.default_rng(41)
for count in (8, 1000, 4096):
    times = np.arange(count)
    values = rng.integers(-10, 11, count)
    for width in (1, 7, 61):
        ids = envelope(times, values, (0, count), width)
        assert np.all(np.diff(ids)>0) and len(ids) <= width*4
        for start in np.unique(np.floor(times * (width/count))):
            bucket = np.flatnonzero(np.floor(times*(width/count)) == start)
            chosen = np.intersect1d(ids, bucket)
            assert bucket[0] in chosen and bucket[-1] in chosen
            assert max(values[chosen]) == max(values[bucket])
            assert min(values[chosen]) == min(values[bucket])
print("异频、单路断点、有界覆盖与有序峰谷通过")
