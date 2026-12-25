# -*- coding: utf-8 -*-
"""设备单元显示隔离、质量、状态和可选趋势。"""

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


from time import monotonic_ns

from PySide6.QtWidgets import QWidget, QGridLayout
from InstructionX_UIKit.medical import MetricTile, SourceToken, DocumentRef, DisplayEvent, MedicalError

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token = SourceToken("metrics", 1)
now = [1000000000]


def event(rev, quality="valid", key="x", **v):
    return DisplayEvent(DocumentRef(token, key, rev), v, now[0], now[0]+1000000000, quality)


w = MetricTile(clock=lambda:now[0])
w.set_source(token, "x")
send = w.bind_source()
assert w.status()["state"] == "waiting"
assert send(event(1, value=0, unit="u", label="M", source="s", quality_bits=0,
                  trend=((0, 8), (1, 0), (2, None), (3, 6), (5, 1))))
expose(w, 305, 218)
assert w.status()["value"] == 0 and w.status()["unit"] == "u"
assert w.status()["quality_bits"] == 0 and "0" in w.accessibleDescription()
assert w.apply_event(event(2, "intermittent", value="2/5", stamp="t", secondary=("A", 0, "u")))
assert w.status()["state"] == "intermittent" and w.status()["unit"] == ""
assert w.status()["secondary"] == ("A", 0, "u")
settle()
w.freeze()
assert w.apply_event(event(3, "offline", value=9, unit="u"))
assert w.status()["frozen"] and w.status()["input"] == "offline"
assert w.status()["value"] == "2/5"
hits = []
w.metric_activated.connect(hits.append)
QTest.mouseClick(w, Qt.LeftButton)
QTest.keyClick(w, Qt.Key_Space)
assert len(hits)==2 and hits[1]["ref"].revision == 2 and hits[0]["latest"].revision == 3
w.follow_latest()
assert w.status()["value"] is None and w.status()["unit"] == "" and w.status()["secondary"] is None
assert w.apply_event(event(4, value=0, unit="raw"))
now[0] += 1000000000
w._readings.check()
assert w.status()["state"] == "expired" and w.status()["value"] is None and w.status()["unit"] == ""
assert w.apply_event(event(5, "missing", value=3))
assert w.status()["value"] is None
rejects(lambda:w.apply_event(event(6, value=None)), "metric.value")
rejects(lambda:w.apply_event(event(6, value=float("inf"))), "reading.value")
rejects(lambda:w.apply_event(event(6, value=2, trend=[(1, 3),(1, None)])), "metric.trend")
rejects(lambda:w.apply_event(event(6, value=3, mode="spline")), "metric.mode")
assert w.status()["ref"].revision == 5
w.clear()
assert not send(event(7, value=1)) and not w.status()
dispose(w)

grid = QWidget()
layout = QGridLayout(grid)
widgets = []
for i in range(64):
    card = MetricTile(grid, clock=None if i==3 else lambda:now[0])
    layout.addWidget(card, i//8, i%8)
    card.set_document(event(0, key=str(i), value=i, mode="line"))
    widgets.append(card)
expose(grid, 1680, 990)
for rev in range(1, 6):
    for i, card in enumerate(widgets):
        assert card.apply_event(event(rev, key=str(i), value=i*rev,
                                      trend=[(j, j*i) for j in range(32)], mode="step"))
    settle(16)
widgets[1].freeze()
widgets[1].disconnect_source()
widgets[2].apply_event(event(6, "missing", "2"))
t = monotonic_ns()
widgets[3].set_document(DisplayEvent(DocumentRef(token, "3"), {"value":3}, t, t+50000000))
settle(120)
assert widgets[3].status()["state"] == "expired" and widgets[3]._readings.states["3"] == "expired"
assert widgets[0].status()["value"] == 0 and widgets[2].status()["state"] == "missing"
assert widgets[1].status()["frozen"] and widgets[1].status()["input"] == "offline"
assert widgets[63].status()["value"] == 315
dispose(grid)
print("设备数值 64 单元、时效、标识、质量位、断流与零、冻结、复合值、间歇和缺口通过")
