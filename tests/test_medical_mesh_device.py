# -*- coding: utf-8 -*-
"""验证分区网格的真实设备像素、裁剪与局部替换的上传范围。"""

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
from dataclasses import replace
from PySide6.QtGui import QImage
from InstructionX_UIKit.medical import Mesh, DocumentRef, SourceToken
from InstructionX_UIKit.medical._render.mesh_device import vertices
from InstructionX_UIKit.medical._render.mesh_geometry import DrawPart, MeshScene
from InstructionX_UIKit.medical._render.view import View, ink

token = SourceToken("surface", 1)
v = [[-.8, -.8, 0], [.8, -.8, 0], [.8, .8, 0], [-.8, .8, 0]]
f = [[0, 1, 2], [0, 2, 3]]
first = Mesh(DocumentRef(token, "A"), v, f, "A", uv=[[0, 0], [1, 0], [1, 1], [0, 1]])
second = replace(first, partition="B", ref=DocumentRef(token, "B"))
front = np.eye(4)
front[2, 3] = -.4
assert np.allclose(vertices(first)[:, 3:6], (0, 0, 1))
assert np.allclose(vertices(replace(first, faces=None))[:, 3:6], 0)


class Sample(View):
    _preferred = "rhi"

    def __init__(self):
        super().__init__()
        self.a = DrawPart(first, front, front, color="medical.rose", clip=(1., 0., 0., 0.))
        self.b = DrawPart(second, np.eye(4), np.eye(4), color="medical.mint")
        self.parts = [self.a, self.b]

    def _layer(self):
        return MeshScene(tuple(self.parts), QRectF(0, 40, 350, 220), (400, 300))

    def color(self, x, y):
        im = self.grab().toImage()
        return im.pixelColor(round(x*im.width()/400), round(y*im.height()/300))


w = Sample()
expose(w, 400, 300)
if app.platformName() not in ("offscreen", "minimal"):
    print(w.render_info())
    assert w.backend == "rhi", w.render_info()
    state = w._surface.state
    assert state.upload_count == 2
    uploads = state.upload_bytes
    assert w.color(320, 150).red() > w.color(320, 150).green()
    assert w.color(102, 150).green() > w.color(102, 150).red()
    assert w.color(300, 35).name() == ink("medical.mesh").name()
    assert w.color(355, 125).name() == ink("medical.mesh").name()
    w.a.matrix[0, 3] = .2
    w._refresh()
    settle()
    assert w.color(220, 140).green() > w.color(220, 140).red()
    assert state.upload_count == 2 and state.upload_bytes == uploads
    previous = state.group.groups["B"].vertex
    w.a.mesh = replace(first, ref=replace(first.ref, revision=1))
    w._refresh()
    settle()
    assert state.upload_count == 3 and state.group.groups["B"].vertex is previous
    w.parts = [w.a]
    w.a.clip = None
    w.a.style = "wire"
    w._refresh()
    settle()
    assert len(state.group.groups) == 1 and len(state.group.calls) == 2
    assert state.group.groups["A"].edges is not None
    w.a.style = "points"
    w._refresh()
    settle()
    assert w.color(250, 130).name() == ink("medical.mesh").name()
    tile = QImage(8, 8, QImage.Format_RGBA8888)
    tile.fill(ink("medical.cyan"))
    w.a.texture, w.a.style = tile, "solid"
    w._refresh()
    settle()
    tinted = w.color(240, 156)
    assert tinted.blue() > tinted.red()
    w.a.opacity = .25
    w._refresh()
    settle()
    assert w.color(240, 156).blue() < tinted.blue()
    w.parts = []
    w._refresh()
    settle()
    assert state.resident_bytes == 0
    print("[通过] 设备深度、裁剪、限界、点面线切换、纹理、透明度和局部上传")
else:
    assert w.backend == "raster"
    print("[跳过] 离屏无设备，已核对法向、顶点和软件回退")
dispose(w)
