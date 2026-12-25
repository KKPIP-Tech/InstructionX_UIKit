# -*- coding: utf-8 -*-
"""核对实时样本语义和资源释放。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from fractions import Fraction
import numpy as np
from InstructionX_UIKit.medical import BufferLease, Channel, ClockMap, SignalBlock, SignalWindow, SourceToken


def fail(fn, error=ValueError):
    try:
        fn()
    except error:
        return
    raise AssertionError("无效输入未拒绝")


def main():
    token = SourceToken("a", 2)
    channels = (Channel("a", "mV", .005, 2),)
    values = np.arange(400, dtype=">i2")
    part = SignalBlock(token, channels, values, Fraction(500), 100, 12)
    frozen = SignalWindow([part])
    values[:] = 0
    assert part.time_ns(225) == 250000012 and part.end_ns == 800000012
    assert part.slice(25, 200).first_seq == 125 and part.raw[100, 0] == 100
    assert frozen.blocks[0].channels[0].physical(202) == 1
    fail(lambda: part.raw.setflags(write=True))
    fail(lambda: part.quality.setflags(write=True))
    fail(lambda: SignalBlock(token, channels, [1, 2], 0))
    fail(lambda: SignalBlock(token, channels, [1, 2], 2, times_ns=[0, 0]))
    fail(lambda: SignalBlock(token, channels, [1, 2], 2, quality=[0]))
    part = SignalBlock(token, channels, [None, 2, np.nan], 3, times_ns=[0, 20, 50])
    assert part.quality[:, 0].tolist() == [1, 0, 1]
    assert part.time_ns(2) == 50 and Channel("x").physical(0) is None
    assert ClockMap(2, 3, 1, Fraction(3, 2)).local(4) == 6
    releases = []
    lease = BufferLease(values, lambda: (releases.append(True), lease.close()))
    held = lease.retain()
    lease.close()
    assert not releases and held.array.dtype.str == ">i2"
    held.close()
    held.close()
    assert releases == [True]
    fail(lambda: held.array, RuntimeError)
    fail(lambda: BufferLease(values, capacity=2))
    print("[通过] 数据只读、异步缓冲共享、原始时基、缺测与标定")


if __name__ == "__main__":
    main()
