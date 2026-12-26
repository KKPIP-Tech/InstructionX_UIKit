# -*- coding: utf-8 -*-
"""三维导航与编辑同时按键时，松手只结束最初的操作。"""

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
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit import medical as m


def send(kind, pt, button, held):
    event = QMouseEvent(kind, pt, view.mapToGlobal(pt), button, held, Qt.NoModifier)
    app.sendEvent(view, event)


def press(pt, button=Qt.LeftButton):
    send(QEvent.MouseButtonPress, pt, button, button)


def chord(pt, first=Qt.LeftButton):
    send(QEvent.MouseButtonPress, pt, Qt.MiddleButton, first | Qt.MiddleButton)
    send(QEvent.MouseButtonRelease, pt, Qt.MiddleButton, first)


def release(pt, button=Qt.LeftButton):
    send(QEvent.MouseButtonRelease, pt, button, Qt.NoButton)


ref = m.DocumentRef(m.SourceToken("drag", 1), "a")
mesh = m.Mesh(ref, [[0,0,0], [3,0,0], [0,4,0], [3,4,0]], [[0,1,2], [1,3,2]], partition="one")
view = m.MeshView()
layer = m.SurfaceMeasureLayer(view, mode="distance")
view.set_document(mesh)
view.resize(970, 532)


def p(x, y):
    return view.project("one", (x, y, 0))


a, b, end = p(.4, .4), p(2.7, 3.6), p(.9, .75)
for pt in (a, b):
    press(pt)
    release(pt)
initial = layer.export_json()
initial_camera = view.camera()["angles"]
assert len(layer.annotations()) == 1
press(a)
assert layer._drag
chord(end)
assert view._drag and layer._drag, "中键松开抢走左键手柄"
release(end)
assert layer.measurement()["revision"] == 1 and initial != layer.export_json()
np.testing.assert_allclose(layer.measurement()["value"], np.hypot(2.7-.9, 3.6-.75))
assert view.camera()["angles"] == initial_camera
layer.undo()
assert layer.export_json() == initial
press(a)
release(a)
assert layer.export_json() == initial
for reason in ("escape", "hover", QEvent.WindowDeactivate, QEvent.UngrabMouse):
    press(a)
    send(QEvent.MouseMove, end, Qt.NoButton, Qt.LeftButton)
    assert layer._drag and layer._drag.hit
    if reason == "escape":
        QTest.keyClick(view, Qt.Key_Escape)
    elif reason == "hover":
        send(QEvent.MouseMove, end, Qt.NoButton, Qt.NoButton)
    else:
        app.sendEvent(view, QEvent(reason))
    assert view._drag is None and layer._drag is None
    release(end)
    assert layer.export_json() == initial

press(a)
view.set_camera(pan=(4., 0.))
release(end)
assert layer.export_json() == initial
view.reset_view()
press(a)
send(QEvent.MouseMove, QPointF(-20, -20), Qt.NoButton, Qt.LeftButton)
release(end)
assert layer.measurement()["revision"] == 1
layer.detach()
view._action("cut")
first = view._fraction()
press(a)
chord(a)
assert view._drag
release(a+QPointF(35., 0.))
assert view._fraction() != first
dispose(view)

volume = m.Volume(ref, np.arange(27*25*19, dtype=np.int16).reshape(27,25,19),
                  m.Geometry(np.eye(4), "LPS", "mm", "affine"))
for view in (m.VolumeView(), m.MprView()):
    view.set_document(volume)
    view.resize(970, 532)
    start = (view._region() if isinstance(view, m.VolumeView) else view._part("axial").rect).center()
    end = start+QPointF(45., 22.)
    previous = view._width
    press(start, Qt.RightButton)
    chord(end, Qt.RightButton)
    assert view._drag is not None and view._width == previous
    release(end, Qt.RightButton)
    assert view._drag is None and view._width != previous
    press(start, Qt.RightButton)
    app.sendEvent(view, QEvent(QEvent.UngrabMouse))
    assert view._drag is None
    press(start, Qt.RightButton)
    QTest.keyClick(view, Qt.Key_Escape)
    assert view._drag is None
    dispose(view)

print("通过 三维测量、裁剪与窗宽手势的多键归属、取消和合并移动末点")
