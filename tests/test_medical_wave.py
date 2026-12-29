# -*- coding: utf-8 -*-
"""波形回放、实时源、隐显、断流、缩放、扫线命中与销毁。"""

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

import numpy as np
from tests._worker import in_worker

from InstructionX_UIKit.medical import WaveformView, SignalBlock, SourceToken, Channel, ClockMap
from InstructionX_UIKit.i18n import set_language

now = [0]
w = WaveformView(clock=lambda: now[0])
w.set_texts({"wave": "X"})
assert w._text("wave") == "X"
set_language("en", root=w)
assert w._text("sweep") == "Sweep"
set_language("zh", root=w)
expose(w, 980, 540)
assert not w._timer.isActive()
token = SourceToken("a", 1)
cols = tuple(Channel(str(i), "mV", .01) for i in range(16))
raw = np.arange(16000).reshape(1000, 16) % 90
flags = np.zeros_like(raw)
flags[40:50, 2] = 1


def get(i):
    return SignalBlock(token, cols, raw, 1000, i*1000, i*10**9, flags)


signals = []
w.visible_range_changed.connect(signals.append)
w.set_document(get(0))
w.set_window(.5)
w.set_channels(["2", "6", "14"])
w.set_gain(2., channel="2")
settle()
assert len(w._plots) == 3 and signals[-1]["samples"]["2"] == (0, 499)
QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, w._buttons["sweep"][0].center().toPoint())
assert w.mode == "sweep"
w.seek(200_000_000)
settle()
assert len(w._plots) == 6
assert w._plots[0].span == (500_000_000, 700_000_000)
assert w._plots[1].span == (200_000_000, 500_000_000)
hits = []
w.sample_selected.connect(hits.append)
lane = w._plots[0]
QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, lane.rect.center().toPoint())
assert hits[-1]["sample"].sequence in range(599, 602)
w.play()
now[0] += 180_000_000
w._tick()
assert w.visible_range == (380_000_000, 880_000_000)
w.freeze()
assert not w._timer.isActive()
w.set_mode("scroll")
w.set_channels()
w.set_window(1.)
now[0] = 999_000_000
push = w.bind_source(token, clock_map=ClockMap(0, 0, 1), capacity=2)
first_result = in_worker(push, get(0))
assert first_result
settle()
assert w.input_state == "live"
assert w.visible_range == (0, 10**9)
assert len(w._plots) == 16
assert w.sample_at("2", 45_000_000).quality
w.freeze()
old = w.document
for i in range(1, 5):
    now[0] += 10**9
    assert push(get(i))
now[0] += 180_000_000
settle()
assert w.input_state == "delayed"
now[0] += 330_000_000
settle()
assert w.input_state == "silent" and w.document is old
w.hide()
assert not w._timer.isActive()
w.show()
settle()
assert w.document is old
QTest.keyClick(w, Qt.Key_End)
assert w.visible_range == (4*10**9, 5*10**9)
w.disconnect_source()
assert w.input_state == "offline" and not push(get(5))
push2 = w.bind_source(SourceToken("b", 2))
assert not push(get(6)) and w.document is None
w.resize(360, 230)
theme.set_mode('dark')
settle()
assert not w.grab().isNull()
print(w.render_info())
assert not w.render_info()["failure"]
w.clear()
assert not w._timer.isActive()
w.bind_source(SourceToken("c", 3))
dispose(w)
assert not push2(get(7))
print("波形回放、实时、冻结、断流、隐显、切源与销毁通过")
