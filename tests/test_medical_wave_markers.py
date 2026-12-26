# -*- coding: utf-8 -*-
"""窄导联和悬停、卡尺同帧绘制与源精度。"""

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
from InstructionX_UIKit.medical import (
    Channel, ClockMap, EcgView, SignalBlock, SignalCaliperLayer, SourceToken, WaveformView,
)
from InstructionX_UIKit.medical.ecg import LEADS
from InstructionX_UIKit.medical._render.wave_device import _Lines
from InstructionX_UIKit.medical._render.view import ink, pen
from InstructionX_UIKit.medical._wave_scene import Lane, GRID
from InstructionX_UIKit.medical._signals import aligned_traces
from InstructionX_UIKit.medical.models import SignalWindow

native = app.platformName() not in ("minimal", "offscreen", "minimalegl")
token = SourceToken("grid", 3)
raw = np.zeros((10_000, 16), dtype=np.int16)
raw[2751:2753, :] = [[1000], [-1000]]
raw[6751:6753, :] = [[-950], [975]]
quality = np.zeros_like(raw)
quality[2500:3000, 8] = 1
chs = tuple(Channel(k, "mV", .001) for k in LEADS + ("A", "B", "C", "D"))
data = SignalBlock(token, chs, raw, 1000, quality=quality)
trace = aligned_traces(SignalWindow((data,)))
lines = _Lines(3840, 2160, 1.5)
guide = pen(GRID, .85, True, .8)
lane = Lane("I", QRectF(20., 12., 2300., 50.), (0, 10**10), 35., 17., "medical.mint")
assert not lines.trace(lane, trace["V3"], 1.4, guide)
assert not lines.lines
assert lines.trace(lane, trace["I"], 1.4, guide)
assert len(lines.lines) == 2
bounds, count, payload = lines.lines[-1]
assert bounds == (30, 18, 3480, 93) and count == 10_000
points = np.frombuffer(payload, "=f4", offset=112).reshape(-1, 2)
np.testing.assert_allclose(points[:, 1], 1.5*(35. - trace["I"].values*17.), atol=.0001)
np.testing.assert_allclose(points[:, 0], 1.5*(20. + np.arange(10000)*.23), atol=.00025)
assert lines.bytes == 240 + 8*count
lane.rect.setWidth(20.)
assert not lines.trace(lane, trace["I"], 1.4, guide)
assert lines.bytes == 240 + 8*count
print("通过 每路独立断点、全采样坐标与裁剪、密集输入和上传预算")


def at(img, lane, seq, scale, amplitude=.5):
    x = round(lane.x(seq*1000000)*scale)
    y = round(lane.y(amplitude)*scale)
    colors = [img.pixelColor(x+i, y+j) for i in range(-3, 4) for j in (-1, 0, 1)]
    target = ink(lane.role).getRgb()[:3]
    return min(max(abs(a-b) for a, b in zip(color.getRgb()[:3], target)) for color in colors)



from PySide6.QtCore import QPointF
from InstructionX_UIKit.medical._signals import envelope

lane.rect.setWidth(280.)
compact = _Lines(640, 480, 1.5)
assert compact.trace(lane, trace["I"], 1.4)
clip, size, payload = compact.lines[0]
index = envelope(trace["I"].times, trace["I"].values, lane.span, 420)
assert size == len(index) <= 4*420 and all(i in index for i in (2751, 2752, 6751, 6752))
points = np.frombuffer(payload, "=f4", offset=112).reshape(-1, 2)
np.testing.assert_allclose(points[:, 0], 1.5*(20. + index*.028), atol=.0001)
np.testing.assert_allclose(points[:, 1], 1.5*(35. - trace["I"].values[index]*17.), atol=.0001)
compact.marker(4, 6, 32, "medical.bright", 1.3, dot=(29, 4., "medical.caption"))
assert len(compact.lines) == 4
assert np.frombuffer(compact.lines[-1][2], "=f4", offset=112).tolist() == [6., 43.5, 6., 43.5]
print("通过 窄视口物理列峰谷原时刻、虚线与圆形端帽布局")


def color_difference(image, x, y, role):
    rgb = ink(role).getRgb()[:3]
    px, py = round(x*image.devicePixelRatio()), round(y*image.devicePixelRatio())
    return min(max(abs(left-right) for left, right in zip(image.pixelColor(px+i, py+j).getRgb(), rgb))
               for i in (-1, 0, 1) for j in (-1, 0, 1))


for cls in (WaveformView, EcgView):
    v = cls(clock=lambda: 10**10)
    send = v.bind_source(token, clock_map=ClockMap(0, 0, 1))
    assert send(data)
    expose(v, 1190, 840)
    assert not v.render_info()["failure"]
    last = v.render_info()["uploaded_bytes"]
    lane = v._plots[0]
    v._cursor = QPointF(lane.x(2_751_000_000), lane.y(.6))
    v._refresh()
    settle()
    img = v.grab().toImage()
    if native:
        assert v.render_info()["uploaded_bytes"] > last
    if cls is WaveformView:
        assert color_difference(img, v._cursor.x(), v._cursor.y(), "medical.bright") < 45
    tool = SignalCaliperLayer(v, channel="I", channels=LEADS)
    tool.set_cursor("A", "I", 2751)
    tool.set_cursor("B", "II", 6800)
    last = v.render_info()["uploaded_bytes"]
    settle()
    img = v.grab().toImage()
    assert len(v._plots) == 12 and tool.interval()["a"].raw == 1000
    assert not v.render_info()["failure"]
    if native:
        assert v.render_info()["uploaded_bytes"] > last
        assert v.render_info()["resident_bytes"] <= (16 << 20) + 16
    for row in (0, 3, 5, 8, 11):
        lane = v._plots[row]
        if lane.name == "V3":
            assert v.sample_at("V3", 2_751_000_000).quality
            continue
        assert color_difference(img, lane.x(2_751_000_000), lane.y(1.), tool._roles[0]) < 46
        assert color_difference(img, lane.x(6_800_000_000), lane.y(0.), tool._roles[1]) < 46
    print("通过", cls.__name__, "悬停、卡尺同步、尖峰遮挡与单路缺口")
    dispose(v)
