# -*- coding: utf-8 -*-
"""波形与心电纸的文件缩放范围和采样点核对。"""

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


from PySide6.QtCore import QPoint
from PySide6.QtGui import QWheelEvent
import numpy as np

from InstructionX_UIKit.medical import Channel, EcgView, SignalBlock, SourceToken, WaveformView
from InstructionX_UIKit.medical.ecg import LEADS


def wheel(view, pos, *, angle=0, pixels=0, phase=Qt.NoScrollPhase, mods=Qt.NoModifier, x=0):
    evt = QWheelEvent(pos, view.mapToGlobal(pos), QPoint(0, pixels), QPoint(x, angle),
                      Qt.NoButton, mods, phase, False)
    app.sendEvent(view, evt)
    return evt.isAccepted()


second = 10**9
start = 13*second + 123
stop = start + 10*second
token = SourceToken("record", 1)
channels = tuple(Channel(key, "mV", .001) for key in LEADS)
data = np.tile((np.arange(5000, dtype=np.int16) % 101 - 50)[:, None], (1, 12))
block = SignalBlock(token, channels, data, 500, first_ns=start)

for cls in (EcgView, WaveformView):
    w = cls()
    w.set_document(block)
    expose(w, 950, 570)
    events = []
    w.visible_range_changed.connect(events.append)
    lane = w._plots[2]
    point = lane.rect.center()
    for _ in range(7):
        assert not wheel(w, point, angle=-120)
    QTest.keyClick(w, Qt.Key_Minus)
    assert not events and w.visible_range == (start, stop)
    if cls is EcgView:
        assert len(w._plots) == 13
        for n, part in enumerate(w._plots[:12]):
            a = start + n%4 * (10*second//4)
            assert part.span == (a, a + 10*second//4)
            assert w._series[part.name].sample_bounds(part.span) == (n%4*1250, (n%4+1)*1250-1)
        assert w._plots[-1].span == (start, stop)

    stamp = lane.stamp(point.x())
    for _ in range(2):
        assert wheel(w, point, angle=120, mods=Qt.ControlModifier)
    assert len(events) == 2 and w.visible_range[1]-w.visible_range[0] == 6_400_000_000
    settle()
    assert abs(w._plots[2].stamp(point.x())-stamp) <= 1
    assert not wheel(w, point, phase=Qt.ScrollEnd)
    assert not wheel(w, point, x=120)
    assert len(events) == 2
    assert wheel(w, point, pixels=-100, phase=Qt.ScrollUpdate, mods=Qt.ControlModifier)
    assert w.visible_range[1]-w.visible_range[0] == 8*second
    assert wheel(w, point, angle=-120, mods=Qt.ControlModifier)
    assert w.visible_range == (start, stop)
    w.set_window(5)
    w.seek(stop)
    assert w.visible_range == (stop-5*second, stop)
    QTest.keyClick(w, Qt.Key_Minus)
    assert w.visible_range == (start, stop)
    w.set_window(60)
    assert w.visible_range == (start, stop)
    w.set_window(10)
    if cls is EcgView:
        w.set_speed(12.5)
        assert w.visible_range == (start, stop)
        w.set_speed(25)
        assert w.visible_range == (start, stop)
        w.set_speed(50)
        assert w.visible_range == (start, start+5*second)
        w.set_speed(25)
        w.set_layout("12x1")
        w.resize(840, 394)
        settle()
        pt = w._plots[0].rect.center()
        assert wheel(w, pt, angle=-120) and w._vertical > 0
        assert w.visible_range == (start, stop)
        assert not wheel(w, pt, phase=Qt.ScrollEnd)
        w.set_layout("3x4")
        w.resize(950, 570)
        settle()
        assert wheel(w, point, angle=120*80, mods=Qt.ControlModifier)
        settle()
        a, b = w.visible_range
        assert start <= a < b <= stop and b-a == 16_000_000
        for part in w._plots[:4]:
            lo, hi = w._series[part.name].sample_bounds(part.span)
            assert hi-lo >= 1
        w.set_window(10)

    w.set_document(block.slice(0, 250))
    assert w.visible_range == (start, start+second//2)
    w.set_document(block)
    assert w.visible_range == (start, stop)
    send = w.bind_source(token)
    assert send(block.slice(0, 250))
    settle()
    assert w.visible_range == (start+second//2-10*second, start+second//2)
    assert not w.render_info()["failure"]
    dispose(w)
print("通过 连滚、分栏时基、定位、触控板、走速、短文件换源与实时首块", app.platformName())
