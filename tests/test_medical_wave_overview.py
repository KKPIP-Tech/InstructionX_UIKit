# -*- coding: utf-8 -*-
"""按原始数据校验概览桶、曲线原生路径和源点身份。"""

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
from InstructionX_UIKit._draw import array_polygon
from InstructionX_UIKit.medical import Channel, SignalBlock, SourceToken, WaveformView
from InstructionX_UIKit.medical._wave_scene import _overview_peaks

rng = np.random.default_rng(632)
for n in (1, 3, 4, 128, 9942, 10000):
    samples = rng.normal(size=n)
    valid = rng.random(n) > .22
    for size in (2, 11, 255, 478, 512):
        reference = np.array([bucket.max() for bucket in
                              np.array_split(np.where(valid, np.abs(samples), 0), size) if len(bucket)])
        np.testing.assert_array_equal(_overview_peaks(samples, valid, size), reference)
points = array_polygon(samples[1::2], samples[0::2])
expected = points.at(218)
samples[:] = -9999
assert points.at(218) == expected
assert not array_polygon([], [])
print("通过 逐桶比较概览峰值、质量位、极短记录、非连续输入和独立坐标所有权")

for backend in ("raster", "canvas"):
    w = WaveformView(backend=backend)
    array = np.zeros((10000, 2))
    array[1001:1004, 0] = (1., -1., 0.)
    array[2200:4400, 1] = np.nan
    w.set_document(SignalBlock(SourceToken("points", 5), (Channel("A"), Channel("B")), array, 1000))
    expose(w, 976, 526)
    assert w.visible_range == (0, 10**10)
    assert w.sample_at("A", 1001*10**6).raw == 1
    assert w.sample_at("B", 3000*10**6).quality == 1
    assert not w.render_info()["failure"]
    lane = w._plots[0]
    x = lane.x(1001*10**6)
    base = lane.y(.5)
    img = w.grab().toImage()
    dpr = w.devicePixelRatioF()
    hit = [img.pixelColor(round(x*dpr)+n, round(base*dpr)) for n in range(-3, 4)]
    assert max(c.green()-c.red() for c in hit) > 90, [c.getRgb() for c in hit]
    dispose(w)
print("通过 原生路径和软件路径的单样本尖峰、缺口与命中")
