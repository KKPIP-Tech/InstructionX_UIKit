# -*- coding: utf-8 -*-
"""验证实时波形的实例化设备坐标、峰值和参考路径。"""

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


for cls in (WaveformView, EcgView):
    view = cls(clock=lambda: 10_000_000_000)
    send = view.bind_source(token, clock_map=ClockMap(0, 0, 1))
    assert send(data)
    view.set_window(10)
    expose(view, 1640, 984)
    for arrangement in (("12x1", "6x2", "3x4") if cls is EcgView else ("16",)):
        if cls is EcgView:
            view.set_layout(arrangement)
        settle()
        img = view.grab().toImage()
        assert img.size() == view.size()*view.devicePixelRatioF()
        info = view.render_info()
        assert not info["failure"], info
        if native:
            assert info["backend"] == "rhi" and info["uploaded_bytes"] > 0, info
            assert 0 < info["resident_bytes"] <= (16 << 20) + 16, info
        direct, missing = view._plots[0], view._plots[8]
        assert direct.name == "I" and missing.name == "V3"
        assert at(img, direct, 2751, info["dpr"]) < 76, (info, arrangement)
        # 第九行的曲线和缺口文字可能同为琥珀色。沿尖峰的整段检测，避免把单个字形当作连线。
        for lane, present in ((direct, True), (missing, False)):
            levels = np.linspace(-.85, .85, 33)
            coverage = sum(at(img, lane, 2751, info["dpr"], level) < 68 for level in levels)
            assert (coverage >= 29 if present else coverage <= 23), (lane, arrangement, coverage)
        assert view.sample_at("I", 2751000000).value == 1.
        assert view.sample_at("V3", 2751000000).value is None
        print(cls.__name__, arrangement, info["backend"], info["device"])
    if cls is WaveformView:
        view.set_mode("sweep")
        settle()
        assert not view.grab().isNull()
        view.set_mode("scroll")
    tool = SignalCaliperLayer(view, channel="II")
    tool.set_cursor("A", "V3", 2000)
    tool.set_cursor("B", "V3", 4000)
    settle()
    assert tool.interval()["reason"] == "acrossGap" and not view.grab().isNull()
    tool.detach()
    view.rebuild_surface()
    settle()
    assert not view.render_info()["failure"] and not view.grab().isNull()
    dispose(view)
print("通过 真实视口可见样本、同步导联、标尺、扫线、重建设备与跨缺口卡尺")
