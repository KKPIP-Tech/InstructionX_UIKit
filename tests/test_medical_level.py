# -*- coding: utf-8 -*-
"""窗宽窗位输入、端点和只读标定域。"""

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
import numpy as np
from InstructionX_UIKit.medical import (
    DocumentRef, FrameRef, Geometry, ImageViewport, SourceToken, frame_image,
)

token = SourceToken("target", 1)
ref = DocumentRef(token, "a")
geo = Geometry(np.diag([.5, .8, 2, 1]), "LPS", "mm", "affine")
a = np.arange(-2048, 2048, dtype=np.int16).reshape(64, 64)
frame = FrameRef(ref, a, geo, window=(-100, 8192), slope=2, intercept=-100,
                 photometric="MONOCHROME1", unit="u")
frames = [frame, replace(frame, ref=replace(ref, key="b"), pixels=a[::-1])]
native = app.platformName() not in ("minimal", "offscreen", "minimalegl")

from InstructionX_UIKit.medical import WindowLevelEditor

w = WindowLevelEditor()
view = ImageViewport(controls=False)
view.set_document(frame)
expose(view, 540, 408)
expose(w, 536, 420)
probe = view.probe_at(view.image_to_view(10, 20))
updates = []


def update(state):
    updates.append(state)
    if state:
        view.set_window(state["center"], state["width"], invert=state["invert"])


w.window_changed.connect(update)
w.set_document(frame, presets={"target": ("x", -50, 500)})
settle()
assert w.state()["domain"] == (-4196, 3994)
assert w._counts.sum() == frame.pixels.size
w.set_preset("target")
assert w.state()["width"] == 500 and w.state()["preset"] == "target"
w._fields[0].setValue(400)
assert w.state()["preset"] == "custom" and w.state()["width"] == 400
w.set_window(-100, 4500)
hist = w._hist
bounds = hist._region()
left = QPointF(hist._x(hist._positions()[0]), bounds.bottom()).toPoint()
right = bounds.bottomRight().toPoint()
QTest.mousePress(hist, Qt.LeftButton, pos=left)
QTest.mouseMove(hist, right)
QTest.mouseRelease(hist, Qt.LeftButton, pos=right)
assert w.state()["width"] == 1 and w._fields[0].value() == 1
last = w.state()
for c, width in ((0, -3), (0, 0), (0, .9), (float("nan"), 12), (30, float("inf"))):
    try:
        w.set_window(c, width)
    except ValueError:
        pass
    else:
        raise AssertionError("非法参数未拒绝")
    assert w.state() == last
w.set_preset("full")
assert w.state()["width"] == 8191
w.set_inverted(True)
assert view.window_level()["invert"] and view.probe_at(view.image_to_view(10, 20)) == probe
w.reset()
assert w.state()["center"] == -100 and not w.state()["invert"]
w.set_read_only(True)
state = w.state()
QTest.keyClick(hist, Qt.Key_Right)
assert state == w.state() and not w._fields[1].isEnabled()
w.set_read_only(False)
mask = np.zeros(a.shape, bool)
mask[:20] = True
w.set_document(replace(frame, valid=mask))
assert w._counts.sum() == 20*64
w.set_texts({"imageWindow": "W/L"})
assert w._title.text() == "W/L"
theme.set_mode("dark")
assert not w.grab().isNull()
if native:
    assert view._surface.state.upload_count == 1 and view.backend == "rhi"
w.clear()
assert updates[-1] is None and not hist.isEnabled()
dispose(view)
dispose(w)
print("通过 输入范围、预设失效、交叉手柄、无效窗和源值保护", app.platformName())
