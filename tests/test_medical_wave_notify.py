# -*- coding: utf-8 -*-
"""实时波形输入的有界通知与寿命。"""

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


from threading import get_ident
from tests._worker import in_worker
import numpy as np
from InstructionX_UIKit.medical import Channel, SignalBlock, SourceToken, WaveformView

channel = (Channel("X", "uV", .1),)
token = SourceToken("stream", 1)
view = WaveformView()
expose(view)
updates = []
view.visible_range_changed.connect(lambda s: updates.append((get_ident(), s["samples"])))
send = view.bind_source(token, history_seconds=2, capacity=220)
sink = view._input
calls = []
post = sink._post


def notify():
    calls.append(get_ident())
    post()


def block(i, token=token):
    return SignalBlock(token, channel, np.full(10, i, dtype=np.int16), 1000, i*10, i*10_000_000)


def produce(start, stop):
    def publish():
        return [send(block(i)) for i in range(start, stop)]

    results = in_worker(publish, timeout=2)
    assert len(results) == stop-start and all(results)


sink._post = notify
view._timer.stop()
produce(0, 200)
assert len(calls) == 1 and calls[0] != get_ident()
assert view.document is None
settle(30)
assert updates[-1] == (get_ident(), {"X": (0, 1999)})
assert not sink._pending and view.document.blocks[-1].end_seq == 2000
print("通过 后台连续两百块仅投递一次，未等轮询即可在主线程更新")

view.freeze()
snapshot = view.document
produce(200, 240)
settle()
assert len(calls) == 1 and view.document is snapshot
view.follow_latest()
assert view.document.blocks[-1].end_seq == 2400
view.hide()
produce(240, 270)
settle(20)
assert not view._timer.isActive() and len(calls) == 1
view.show()
settle()
assert view.document.blocks[-1].end_seq == 2700
produce(270, 280)
assert sink._pending
replaced = SourceToken("stream", 2)
send2 = view.bind_source(replaced)
settle()
assert view.document is None and not sink._pending and not send(block(280))
assert send2(block(0, replaced))
assert sink._pending
delete(view)
settle()
assert not send2(block(1, replaced))
print("通过 冻结及隐藏期间暂停投递、追到最新、待处理期间切源及销毁")
