# -*- coding: utf-8 -*-
"""同步规则波形块和通用索引一致，窗口冻结时仍保留原始数据引用。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()


from dataclasses import replace
from fractions import Fraction
import numpy as np
from InstructionX_UIKit.medical import Channel, SignalBlock, SignalWindow, SourceToken, WaveformView
from InstructionX_UIKit.medical._signals import Trace, traces, aligned_traces

token = SourceToken("sync", 7)
channels = tuple(Channel(str(i), "mV", -.02 if i%2 else .02, i) if i else Channel("0")
                 for i in range(16))
blocks = []
for n in range(1000):
    raw = (np.arange(n*160, (n+1)*160).reshape(10, 16) % 259).astype(np.int16)
    flags = np.zeros((10, 16), dtype=np.uint16)
    flags[:, 15] = 1
    if 48 <= n < 80:
        flags[:, 8] = 2
    if n == 51:
        raw[5:7, 3] = [31103, -25460]
        flags[9, 5] = 4
    blocks.append(SignalBlock(token, channels, raw, 1000, n*10, n*10_000_000, quality=flags, revision=n))
window = SignalWindow(blocks)
slow, fast = traces(window), aligned_traces(window)
assert len({id(s.times) for s in fast.values()}) == 1
assert len({id(s.offsets) for s in fast.values()}) == 1
assert fast["8"].runs == [(0, 480), (800, 10_000)]
assert fast["15"].runs == [] and not fast["15"].sample(42).value


def compare(left, right):
    assert tuple(left) == tuple(right)
    for key, a in left.items():
        b = right[key]
        assert (a.end, a.channel, a.rate, a.runs, a.scale) == (b.end, b.channel, b.rate, b.runs, b.scale)
        for name in ("quality", "raw", "values", "times", "offsets", "valid"):
            np.testing.assert_array_equal(getattr(a, name), getattr(b, name))
        for i in (0, 9, 10, len(a.times)-1, len(a.times)//2):
            if i < len(a.times):
                assert a.sample(i) == b.sample(i)
        for span in ((0, 10**10), (480_000_000, 800_000_000), (503_100_000, 553_700_000)):
            assert list(a.gaps(span)) == list(b.gaps(span))
            assert [t.tolist() for t in a.spans(span, 17)] == [t.tolist() for t in b.spans(span, 17)]


compare(slow, fast)
print("通过 同步十秒窗逐路对照、单路缺口、尖峰、零位、未知标定、全程无效与修订号")
for change in (
        dict(first_ns=10_000_001), dict(first_seq=12), dict(segment="other"),
        dict(channels=tuple(reversed(channels))), dict(rate=1001),
        dict(times_ns=np.arange(10)*1_000_000+10_000_000),
        dict(channels=channels[:1], raw=np.arange(10), quality=None)):
    altered = SignalWindow((blocks[0], replace(blocks[1], **change)))
    result = aligned_traces(altered)
    assert all(type(item) is Trace for item in result.values())
    compare(traces(altered), result)
changed = replace(blocks[0], rate=Fraction(30000, 1001))
fractional = SignalWindow((changed, replace(changed, first_seq=10, first_ns=changed.end_ns)))
compare(traces(fractional), aligned_traces(fractional))
assert type(aligned_traces(fractional)["0"]) is Trace
print("通过 不同通道集、跳号、换段、异频、非整纳秒与显式时间轴独立处理")

view = WaveformView()
push = view.bind_source(token, capacity=1000, history_seconds=10)
for block in blocks:
    assert push(block)
view.freeze()
original = view.document
assert original.end_ns == 10_000_000_000
for n, block in enumerate(blocks):
    assert push(replace(block, first_seq=10000+n*10, first_ns=10_000_000_000+block.first_ns))
assert view.document is original
assert view.sample_at("3", 515_000_000).raw == 31103
view.follow_latest()
assert view.document.blocks[0].first_seq == 10000
assert original.blocks[0] is blocks[0] and original.end_ns == 10_000_000_000
assert view.sample_at("3", 10_515_000_000).raw == 31103
assert view.sample_at("3", 515_000_000) is None
dispose(view)
print("通过 同步块跨整窗覆盖、冻结保留原引用和恢复最新样本")
