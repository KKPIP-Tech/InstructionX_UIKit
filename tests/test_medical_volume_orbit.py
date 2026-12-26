# -*- coding: utf-8 -*-
"""三维体绘制统一旋转、平移与缩放，掩膜和射线使用一致的坐标。"""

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

from dataclasses import replace
from InstructionX_UIKit.medical._render.view_cube import ray_basis

data = np.full((22, 23, 24), 255, np.uint16)
affine = np.diag([.6, .82, 1., 1.])
affine[1, 2] = .09
geo = m.Geometry(affine, "RAS", "mm", "affine")
vol = m.Volume(ref, data, geo)
view = m.VolumeView(controls=False)
view.resize(760, 513)
view.set_document(vol)
view.set_box_visible(False)
view.set_window(127., 256.)
s = view.rect().center()
target = geo.to_world((10., 11., 10.))
picks, updates = [], []
view.point_picked.connect(picks.append)
view.camera_changed.connect(updates.append)


def ray():
    return view._layer().parts[0]


for perspective in (False, True):
    for a in angles:
        for button, direction in ((Qt.LeftButton, QPoint(1, 0)), (Qt.MiddleButton, QPoint(0, 1))):
            view.set_camera(angles=a, perspective=perspective, focus=target, pan=(0., 0.))
            mid = ray().rect.center()
            near = target-4.*ray().aim
            old = ray_basis(ray())
            updates.clear()
            drag(view, button, s, direction*48, moves=[direction*13, direction*22])
            assert len(updates) == 3
            v = view.project(near)-mid
            assert v.x()*direction.x()+v.y()*direction.y() > 6.
            assert abs(v.x()*direction.y()-v.y()*direction.x()) < 1.e-6
            assert view.project(target) == mid
            drag(view, button, s, direction*(-48))
            assert np.allclose(ray_basis(ray()), old)
            drag(view, button, s, QPoint(), moves=[direction*18])
            assert np.allclose(ray_basis(ray()), old)
        for mod in (Qt.ShiftModifier, Qt.ControlModifier):
            drag(view, Qt.MiddleButton, s, QPoint(47, -19), modifiers=mod)
            assert view.camera()["pan"] == (47., -19.)
            assert view.project(target) == mid+QPointF(47, -19)
            anchor = view.project(target+.75*ray().right+1.5*ray().down)
            hit = view.pick(anchor)
            assert hit
            for i, touch in ((120, False), (-100, True)):
                wheel(view, anchor, i, touch=touch)
                assert (view.project(hit["world"])-anchor).manhattanLength() < .00001
                assert np.allclose(view.pick(anchor)["world"], hit["world"])
            view.set_camera(pan=(0., 0.))
assert not picks
step = view.camera()["step"]
QTest.mouseClick(view, Qt.MiddleButton, pos=s)
assert not picks
QTest.mouseClick(view, Qt.LeftButton, pos=s)
assert len(picks) == 1 and picks[0] and step == picks[0]["step"]
view.reset_view()
assert view.camera()["pan"] == (0., 0.) and step == view.camera()["step"]
for pan in ((float("nan"), 2.), (3.,)):
    try:
        view.set_camera(pan=pan)
    except ValueError:
        pass
    else:
        raise AssertionError("无效平移不应生效")
if app.platformName() not in ("offscreen", "minimal", "minimalegl"):
    view.set_box_visible(False)
    labels = np.zeros_like(data)
    labels[9:13, 10:14, 10:14] = 1
    mask = m.Segmentation(m.Volume(replace(ref, key="labels"), labels, geo), (m.Segment(1, "a"),))
    unit = m.SegmentationLayer(view)
    unit.set_document(mask, m.SpatialMapping(ref, mask.grid.ref, np.eye(4), 1, True))
    unit.set_display("fill", opacity=1.)
    expose(view, 760, 512)
    first = view.render_info()
    assert first["backend"] == "rhi", first
    for perspective in (True, False):
        view.set_camera(angles=(-21., 80., 184.), perspective=perspective, pan=(0., 0.))
        settle()
        before = view.grab().toImage()
        mid = view._region().center()
        dpr = view.devicePixelRatioF()

        def color(image, point):
            return image.pixelColor((point*dpr).toPoint()).getRgb()

        original = color(before, mid)
        assert original != color(before, mid+QPointF(124, 0))
        drag(view, Qt.MiddleButton, s, QPoint(124, 0), modifiers=Qt.ShiftModifier)
        settle()
        after = view.grab().toImage()
        assert color(after, mid+QPointF(124, 0)) == original != color(after, mid)
        assert color(after, mid+QPointF(180, 0)) == color(before, mid+QPointF(56, 0))
        assert view.render_info()["uploaded_bytes"] == first["uploaded_bytes"]
dispose(view)
print("通过 透视与正交相机的前表面旋转、焦点、折返、光标缩放、拾取和分割层对齐", app.platformName())
