# -*- coding: utf-8 -*-
"""同步波形增量索引与逐路完整重建对照。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from dataclasses import replace
import numpy as np
from InstructionX_UIKit.medical import Channel, SignalBlock, SourceToken, SignalWindow
from InstructionX_UIKit.medical._signals import aligned_traces, traces, _reuse

token = SourceToken("sync", 1)
channels = tuple(Channel(str(i), "uV", .001, 9) for i in range(4))


def make(n):
    raw = np.arange(40, dtype=np.int16).reshape(10, 4)+n*2
    bad = np.zeros(raw.shape, np.uint16)
    if n in (77, 130, 144):
        bad[0:6, 1] = 1
    return SignalBlock(token, channels, raw, 1000, n*10, n*10_000_000, bad, revision=n)


def compare(window, old):
    actual = aligned_traces(window, old)
    expected = traces(window)
    for key, a in actual.items():
        b = expected[key]
        for name in ("quality", "raw", "values", "times", "offsets", "valid"):
            np.testing.assert_array_equal(getattr(a, name), getattr(b, name))
        assert a.runs == b.runs and a.scale == b.scale
        for i in (0, 9, 10, len(a.times)-1, len(a.times)//2):
            assert a.sample(i) == b.sample(i)
        for span in ((-1, 3*10**9), (1, 31), (a.end+100, a.end+150), (a.end-10**7, a.end),
                     (window.start_ns+101, window.end_ns-450), (window.start_ns, window.end_ns)):
            assert list(a.gaps(span)) == list(b.gaps(span))
            assert a.sample_bounds(span) == b.sample_bounds(span)
    return actual


all_blocks = tuple(make(n) for n in range(300))
first = all_blocks[:120]
current = aligned_traces(SignalWindow(first))
initial = current["0"].raw.copy()
for n in (1, 2, 19, 30, 32, 33, 84, 120, 154):
    shifted = all_blocks[n:n+120]
    assert _reuse(shifted, current, 10)[0] == max(120-n, 0)
    result = compare(SignalWindow(shifted), current)
    assert not np.shares_memory(current["0"].raw, result["0"].raw)
np.testing.assert_array_equal(current["0"].raw, initial)
print("通过 滑动窗口逐点、原值、修订号、断点与显式边界重建对照")

for update in (dict(raw=-first[42].raw), dict(revision=42, quality=None, raw=np.zeros((10, 4))),
               dict(channels=channels[::-1]), dict(token=SourceToken("other", 2))):
    new = list(first)
    if "token" in update:
        new = [replace(b, **update) for b in first]
    else:
        new[42] = replace(first[42], **update)
    assert _reuse(tuple(new), current, 10) == (0, None)
    compare(SignalWindow(new), current)

item = all_blocks[120]
for update in (dict(raw=item.raw.astype(np.float32)+.25), dict(first_seq=1303),
               dict(first_ns=item.first_ns+500), dict(segment="new"), dict(channels=channels[::-1])):
    compare(SignalWindow(first[1:]+(replace(item, **update),)), current)
compare(SignalWindow(first[1:]), current)
print("通过 同序号数据替换、混合类型、代次、通道重排、切段和时间变动")
