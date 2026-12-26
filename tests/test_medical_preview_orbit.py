# -*- coding: utf-8 -*-
"""三维预览与切面分别响应连续鼠标输入，单击定位与旋转互斥。"""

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
from PySide6.QtCore import QPoint
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render.sections import rotation


def drag(view, button, start, delta, *, modifiers=Qt.NoModifier, moves=()):
    QTest.mousePress(view, button, modifiers, start)
    for step in moves:
        QTest.mouseMove(view, start+step)
    QTest.mouseRelease(view, button, modifiers, start+delta)


angles = ((0., 0., 0.), (-21., 80., 184.), (10., 90., -34.), (70., -90., 135.), (132., 55., 141.))
ref = m.DocumentRef(m.SourceToken("session", 7), "model")
from PySide6.QtGui import QWheelEvent


def wheel(view, anchor, amount, *, touch=False):
    event = QWheelEvent(anchor, view.mapToGlobal(anchor),
                        QPoint(0, amount) if touch else QPoint(),
                        QPoint() if touch else QPoint(0, amount),
                        Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False)
    app.sendEvent(view, event)
    assert event.isAccepted()

from InstructionX_UIKit.medical._render.view_cube import ray_basis

voxels = np.zeros((24, 26, 30), np.uint16)
voxels[2:-2, 2:-2, 2:-2] = 199
vol = m.Volume(ref, voxels, m.Geometry(np.eye(4), "LPS", "mm", "affine"))
v = m.MprView()
v.resize(960, 666)
v.set_document(vol)
v.set_window(99., 200.)
v.set_angles(14., 15., -8.)
v.set_zoom(1.31)
v.set_pan("axial", 15., -12.)
origin = v.plane_state()
data = []
v.position_changed.connect(data.append)


def ray():
    return v._part("spaceView")


s = ray().rect.center().toPoint()
for a in angles:
    for button in (Qt.LeftButton, Qt.MiddleButton):
        v.set_preview(angles=a)
        center = ray().center.copy()
        front = center-4.*ray().aim
        p = ray().project(front)
        basis = ray_basis(ray())
        drag(v, button, s, QPoint(38, 0), moves=[QPoint(20, 0)])
        q = ray().project(front)
        assert q.x() > p.x()+4. and abs(q.y()-p.y()) < .000001
        drag(v, button, s, QPoint(-38, 0))
        assert np.allclose(ray_basis(ray()), basis)
        drag(v, button, s, QPoint(), moves=[QPoint(0, 53)])
        assert np.allclose(ray_basis(ray()), basis)
for modifier in (Qt.ShiftModifier, Qt.ControlModifier):
    v.set_preview(pan=(0., 0.))
    drag(v, Qt.MiddleButton, s, QPoint(36, -28), modifiers=modifier)
    assert v.plane_state()["preview"]["pan"] == (36., -28.)
    assert ray().project(center) == ray().rect.center()+QPointF(36., -28.)
anchor = ray().project(center+ray().down*3.+ray().right*5.)
hit = ray().pick(v._layer(), anchor)
assert hit
wheel(v, anchor, 120)
assert (ray().project(hit["world"])-anchor).manhattanLength() < 1.e-6
assert v.plane_state()["preview"]["zoom"] > 1.16
QTest.mouseClick(v, Qt.MiddleButton, pos=s)
now = v.plane_state()
assert not data
assert all(now[k] == origin[k] for k in ("angles", "planes", "zoom"))
assert now["position"]["world"] == origin["position"]["world"] and v._pan["axial"] == (15., -12.)
target = anchor.toPoint()
expected = ray().pick(v._layer(), QPointF(target))
QTest.mouseClick(v, Qt.LeftButton, pos=target)
assert len(data) == 1 and np.allclose(v.position()["world"], expected["world"])
preview = v.plane_state()["preview"]
pos = v._part("axial").rect.center().toPoint()
drag(v, Qt.MiddleButton, pos, QPoint(12, -75))
assert v._pan["axial"] == (27., -87.) and v.plane_state()["preview"] == preview
QTest.mousePress(v, Qt.MiddleButton, pos=s)
v.set_layout("linked")
QTest.mouseRelease(v, Qt.MiddleButton, pos=s+QPoint(20, 0))
assert v.plane_state()["preview"] == preview and v._drag is None
v.reset_view()
assert v.plane_state()["preview"]["pan"] == (0., 0.) and v.plane_state()["preview"]["zoom"] == 1.16
dispose(v)
print("通过 三维分区旋转、平移与光标锚定，反查一致且二维中键和切片定位相互独立")
