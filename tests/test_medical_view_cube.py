# -*- coding: utf-8 -*-
"""验证三维方向方片和相机正反面。"""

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
from PySide6.QtGui import QImage, QPainter
from InstructionX_UIKit.medical import DocumentRef, Geometry, Volume, SourceToken, Mesh, MeshView, VolumeView
from InstructionX_UIKit.medical._render.view_cube import faces, caption, draw_cube, ray_basis
from InstructionX_UIKit.medical._render.sections import rotation
from InstructionX_UIKit.medical._render.view import ink
from dataclasses import replace

ref = DocumentRef(SourceToken("object", 1), "surface")
vol = Volume(ref, np.zeros((6, 6, 6), np.uint16), Geometry(np.eye(4), "LPS", "mm", "affine"))

w = VolumeView()
w.resize(824, 466)
directions = ((0, 0, 0), (0, 0, 180), (90, 0, 0), (-90, 0, 0), (0, 0, 90), (0, 0, -90))
for space in ("LPS", "RAS"):
    w.set_document(replace(vol, geometry=Geometry(np.eye(4), space, "mm", "affine")))
    for angles, mark in zip(directions, "APFHLR"):
        w.set_camera(angles=angles)
        ray = w._layer().parts[0]
        basis = ray_basis(ray)
        visible = faces(basis, w._text, anatomical=True)
        assert len(visible) == 1 and visible[0].mark == mark
        f = visible[0]
        assert abs(f.area-1.) < 1.e-7 and mark in caption(f, w._text, anatomical=True)
        assert np.dot(ray.eye-ray.center, f.sign*ray.grid.axes[:, f.axis]) > 0
        sides = [a-b for a, b in zip(f.points, f.points[1:]+f.points[:1])]
        assert all(abs(QPointF.dotProduct(d, d)-4.) < 1.e-6 for d in sides)
        assert abs(QPointF.dotProduct(sides[0], sides[1])) < 1.e-6

w.set_texts(dict(orientationOblique="~{plane} {face}", orientationCoronalTilt="CC",
                 posteriorLetter="PP", meshAxisZ="Z0", orientationNegative="({axis})"))
w.set_camera(angles=(-21., 80., 184.), perspective=True)
ray = w._layer().parts[0]
basis = ray_basis(ray)
fs = faces(basis, w._text, anatomical=True)
assert len(fs) == 3 and caption(fs[-1], w._text, anatomical=True) == "~CC PP"
for i, a in enumerate(fs):
    for b in fs[:i]:
        assert sum((u-v).manhattanLength() < 1.e-7 for u in a.points for v in b.points) == 2
assert faces(np.eye(3), w._text, anatomical=False)[0].mark == "(Z0)"
w.set_texts({})
for mode in ("dark", "light"):
    theme.set_mode(mode)
    image = QImage(920, 600, QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(2.)
    image.fill(ink("medical.image"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    draw_cube(p, QRectF(0, 0, 460, 300), np.eye(3), w._text)
    draw_cube(p, QRectF(345, 0, 62, 50), basis, w._text)
    p.end()
    assert image.pixelColor(736, 60) == ink("medical.image")
    # 整个方片内部四个象限均有连续填色，不依赖文字抗锯齿。
    colors = [image.pixelColor(118+x, 452+y) for x in (-30, 30) for y in (-30, 30)]
    assert len({c.name() for c in colors}) == 1 and colors[0] != ink("medical.image")
    assert image.pixelColor(188, 452) == ink("medical.image")

if app.platformName() not in ("offscreen", "minimal", "minimalegl"):
    w.set_box_visible(False)
    w.set_camera(angles=(0, 0, 0))
    expose(w, 840, 470)
    assert w.backend == "rhi", w.render_info()
    img = w.grab().toImage()
    dpr = img.devicePixelRatio()
    rgb = img.pixelColor(round(73*dpr), round((w.height()-60)*dpr))
    assert rgb.green() > rgb.red()+40, rgb
dispose(w)

m = MeshView()
m.set_document(Mesh(ref, [[0, 0, 0], [2, 0, 0], [0, 2, 0]], [[0, 1, 2]]))
for angles in ((0, 0, 0), (180, 0, 0), (0, 90, 0), (18, 42, 89)):
    m.set_camera(angles=angles)
    for f in faces(rotation(angles), m._text, anatomical=False):
        assert f.sign*m._view_matrix()[2, f.axis] < 0
dispose(m)
print("通过 三维视角正反面、共边、相机投影、高分屏、小窗、主题与文案")
