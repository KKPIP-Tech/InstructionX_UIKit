# -*- coding: utf-8 -*-
"""绕过半圈后，旋转方向和速度仍按当前屏幕的每段指针位移计算。"""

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
from math import sin, pi
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render.sections import rotation
from InstructionX_UIKit.medical._render.view_cube import ray_basis


def send(p, kind=QEvent.MouseMove):
    point = center+QPointF(*p)
    e = QMouseEvent(kind, point, view.mapToGlobal(point),
                    Qt.NoButton if kind == QEvent.MouseMove else Qt.MiddleButton,
                    Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.MiddleButton, Qt.NoModifier)
    app.sendEvent(view, e)
    assert e.isAccepted()


def basis():
    if isinstance(view, m.MeshView):
        return rotation(view.camera()["angles"])
    return ray_basis(view._part("spaceView") if isinstance(view, m.MprView) else view._layer().parts[0])


def turn(p, q, kind=QEvent.MouseMove):
    before = basis()
    send(q, kind)
    after = basis()
    step = np.subtract(q, p)
    # 之前正对相机的方向在此步后应始终沿本次指针切向移动。
    target = (after @ before.T @ (0., 0., -1.))[:2]
    np.testing.assert_allclose(target, step*sin(np.linalg.norm(step)*scale)/np.linalg.norm(step), atol=1.e-9)
    np.testing.assert_allclose(after @ after.T, np.eye(3), atol=1.e-10)
    assert abs(np.linalg.det(after)-1.) < 1.e-10


ref = m.DocumentRef(m.SourceToken("orbit", 1), "mesh")
geo = m.Geometry(np.eye(4), "LPS", "mm", "affine")
doc = m.Volume(ref, np.ones((17, 19, 21), np.int16), geo)
for view in (m.VolumeView(), m.MprView(), m.MeshView()):
    view.resize(1214, 535)
    if isinstance(view, m.MeshView):
        view.set_document(m.Mesh(ref, [[-1, -1, 0], [1, -1, 0], [0, 1, 0]], [[0, 1, 2]], partition="a"))
    else:
        view.set_document(doc)
    is_preview = isinstance(view, m.MprView)
    region = view._part("spaceView").rect if is_preview else view._region()
    center = region.center()
    scale = min(pi/360, 2.6/min(region.width(), region.height()))
    for angle in ((0., 0., 0.), (89., 7., 180.), (-21., 80., 184.), (17., 90., 18.), (25., -90., -7.)):
        (view.set_preview if is_preview else view.set_camera)(angles=angle)
        start = basis()
        path = [(0., 0.), (3.45/scale, 0.), (3.45/scale, 12.5), (3.45/scale+4., 19.75)]
        path += [(path[-1][0]+15.*np.sin(i*.15), path[-1][1]+32.*(1.-np.cos(i*.15))) for i in range(1, 64)]
        send(path[0], QEvent.MouseButtonPress)
        send(path[1])
        for p, q in zip(path[1:], path[2:]):
            turn(p, q)
        for q, p in reversed(list(zip(path[1:], path[2:]))):
            turn(p, q)
        turn(path[1], path[0], QEvent.MouseButtonRelease)
        np.testing.assert_allclose(basis(), start, atol=1.e-9)
        assert view._drag is None
    dispose(view)
print("通过 长拖过半圈再转弯、非共线连续轨迹、反向沿原路径返回和跨越极点")
