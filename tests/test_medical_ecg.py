# -*- coding: utf-8 -*-
"""十二导联的源级时间排列、幅值、缺失导联和实时同步。"""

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

from InstructionX_UIKit.medical import EcgView, Channel, SignalBlock, SourceToken, ClockMap
from InstructionX_UIKit.medical.ecg import LEADS
import numpy as np

now = [10_000_000_000]
token = SourceToken("signal", 1)
order = tuple(reversed(LEADS))
cols = tuple(Channel(key.upper(), "mV", .001) for key in order)
raw = np.tile(np.arange(10000, dtype=np.int16)[:, None] % 100, (1, 12))
q = np.zeros_like(raw)
q[8000:8320, order.index("V3")] = 1
record = SignalBlock(token, cols, raw, 1000, quality=q)
w = EcgView(clock=lambda: now[0])
w.set_document(record)
w.set_events([(7500000000, "E")])
expose(w, 1000, 562)
assert not w._calibrations and "gain" not in w._buttons and "speed" not in w._buttons
w.set_paper_controls(speeds=(12.5, 25, 50), gains=[2.5, 5, 10, 20], pulse=(.5, 128))
settle()
assert abs(w._calibrations[0][2]/w._grid_mm-3.2) < 1.e-6
assert abs(w._calibrations[0][3]/w._grid_mm-5) < 1.e-6
assert "gain" in w._buttons and "speed" in w._buttons
for bad in (dict(speeds=(False,)), dict(gains=(float("nan"),)), dict(pulse=(-1, 1))):
    try:
        w.set_paper_controls(**bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)
assert w._pulse == (.5, 128)
w.set_paper_controls(speeds=(25, 50), gains=(10, 20), pulse=(1, 200))
settle()
assert w.lead_layout == "3x4" and w.rhythm == "II"
assert [l.name for l in w._plots[:4]] == ["I", "AVR", "V1", "V4"]
assert len(w._calibrations) == 4
assert w._plots[-1].span == (0, 10**10)
assert w._plots[1].span == (2500000000, 5000000000)
assert abs(w._calibrations[0][2]/w._grid_mm-5.) < 1.e-6
assert abs(w._calibrations[0][3]/w._grid_mm-10.) < 1.e-6
hits = []
w.lead_selected.connect(hits.append)
lane = w._plots[2]
QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, lane.rect.center().toPoint())
hit = hits[-1]
assert hit['lead'] == "V1" and abs(hit["sample"].sequence-6250) < 8
assert hit["sample"].raw == raw[hit["sample"].sequence, order.index('V1')]
QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, w._buttons["arrangement"][0].center().toPoint())
settle()
assert w.arrangement == "synchronous"
assert {l.span for l in w._plots[:-1]} == {(0, 2500000000)}
w.set_speed(50)
w.set_gain(5)
settle()
assert w.visible_range == (0, 5000000000)
assert abs(w._calibrations[0][2]/w._grid_mm-10.) < 1.e-6
assert abs(w._calibrations[0][3]/w._grid_mm-5.) < 1.e-6
w.set_speed(25)
w.set_rhythm(None)
w.set_layout("6x2")
settle()
assert len(w._plots) == 12 and not any(l.rhythm for l in w._plots)
w.set_layout("12x1")
w.resize(700, 420)
settle()
assert w._max_vertical > 0
QTest.keyClick(w, Qt.Key_Down)
settle()
assert w._vertical > 0
w.resize(940, 850)
w.set_document(SignalBlock(token, cols[1:], raw[:, 1:], 1000))
settle()
assert w._plots[-1].name == "V6" and not w.sample_at("V6", 10000000)
w.bind_source(token, clock_map=ClockMap(0, 0, 0))
w.set_layout("6x2")
w.set_window(2.5)
assert w.push_block(record)
settle(100)
assert w.arrangement == "synchronous" and len(w._plots) == 12
assert {l.span for l in w._plots} == {(7500000000, 10**10)}
assert list(w._series["V3"].gaps(w.visible_range)) == [(8000000000, 8320000000)]
assert all(not list(w._series[name].gaps(w.visible_range)) for name in order if name != "V3"
           and name in w._series)
try:
    w.set_arrangement("sequential")
except ValueError:
    pass
else:
    raise AssertionError("实时不可连续分栏")
w.freeze()
now[0] += 600000000
settle()
assert w.input_state == "silent" and w.viewing_mode == "frozen"
w.follow_latest()
theme.set_mode("dark")
w.resize(500, 340)
settle()
assert w.arrangement == "synchronous" and not w.grab().isNull()
assert not w.render_info()["failure"]
print(w.render_info())
dispose(w)
print("十二导联布局、纸格、缺路、点选与实时同步通过")
