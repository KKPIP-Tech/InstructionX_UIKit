# -*- coding: utf-8 -*-
"""正交网格的前表面沿屏幕位移旋转，统一左键与中键相机手势。"""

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

mesh = m.Mesh(ref, [[-1, -1, 0], [1, -1, 0], [0, 1, 0], [0, 0, -1], [0, 0, 1]],
              [[0, 1, 2], [0, 1, 3], [0, 1, 4]], partition="a")
view = m.MeshView(controls=False)
view.resize(820, 546)
view.set_document(mesh)
changes, picks = [], []
view.camera_changed.connect(changes.append)
view.surface_picked.connect(picks.append)
s = view.rect().center()


def basis():
    return rotation(view.camera()["angles"])


for a in angles:
    for button in (Qt.MiddleButton, Qt.LeftButton):
        for direction in (QPoint(1, 0), QPoint(0, 1), QPoint(-1, 0), QPoint(0, -1)):
            view.set_camera(angles=a, zoom=1.16, pan=(15., -23.))
            start = basis()
            near = start.T @ np.array([0., 0., -.65])
            center = view.project("a", [0., 0., 0.])
            before = view.project("a", near)
            assert (before-center).manhattanLength() < 1.e-6
            changes.clear()
            drag(view, button, s, 50*direction)
            assert len(changes) == 1
            expected = basis()
            displacement = view.project("a", near)-before
            assert displacement.toPoint().dotProduct(direction, displacement.toPoint()) > 10
            assert abs(displacement.x()*direction.y()-displacement.y()*direction.x()) < 1.e-6
            assert center == view.project("a", [0., 0., 0.])
            assert np.allclose(expected @ expected.T, np.eye(3)) and np.isclose(np.linalg.det(expected), 1)
            view.set_camera(angles=a)
            changes.clear()
            drag(view, button, s, 50*direction, moves=[10*direction, 30*direction, 50*direction])
            assert len(changes) == 3 and np.allclose(expected, basis())
            drag(view, button, s, -50*direction)
            assert np.allclose(start, basis())
            drag(view, button, s, QPoint(), moves=[20*direction])
            assert np.allclose(start, basis())
assert not picks
for button, mod in ((Qt.MiddleButton, Qt.ShiftModifier), (Qt.MiddleButton, Qt.ControlModifier),
                    (Qt.RightButton, Qt.NoModifier)):
    old = view.project("a", [0., 0., 0.])
    drag(view, button, s, QPoint(28, -19), modifiers=mod)
    np.testing.assert_allclose((view.project("a", [0., 0., 0.])-old).toTuple(), (28., -19.))
    assert np.allclose(start, basis())
view.reset_view()
QTest.mouseClick(view, Qt.LeftButton, pos=s)
assert len(picks) == 1 and picks[0]["partition"] == "a"
QTest.mouseClick(view, Qt.MiddleButton, pos=s)
assert len(picks) == 1
layer = m.SurfaceMeasureLayer(view)
view._action("cut")
old = basis()
drag(view, Qt.MiddleButton, s, QPoint(44, 70))
assert not np.allclose(old, basis()) and len(picks) == 1
QTest.mousePress(view, Qt.MiddleButton, pos=s)
view.on_ui_deactivated()
assert view._drag is None
view.on_ui_activated()
QTest.mouseRelease(view, Qt.MiddleButton, pos=s)
dispose(view)
print("通过 口扫正交、倾斜及极点视角跟手，松手补帧、折返、拾取、平移和测量状态互不干扰")
