# -*- coding: utf-8 -*-
"""用已知像素核对无设备时曲面的几何、剖切结果与纹理方向。"""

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
from PySide6.QtGui import QImage
from InstructionX_UIKit.medical import Mesh, DocumentRef, SourceToken
from InstructionX_UIKit.medical._render.mesh_geometry import DrawPart, MeshScene
from InstructionX_UIKit.medical._render.mesh_reference import reference
from InstructionX_UIKit.medical._render.view import ink

v = [[-.9,-.9,0],[.9,-.9,0],[.9,.9,0],[-.9,.9,0]]
ref = DocumentRef(SourceToken("local", 4), "surface")
m = Mesh(ref, v, [[0,1,2],[0,2,3]], uv=[[0,0],[1,0],[1,1],[0,1]])
a = DrawPart(m, np.eye(4), np.eye(4))
scene = MeshScene((a,), QRectF(0,0,140,100), (140,100))


def result():
    i = reference(scene, 1.5)
    assert i.width() == 210 and i.height() == 150
    return i.pixelColor


bg = ink(scene.background).name()
assert result()(70,60).name() != bg
a.clip = (1., 0., 0., 0.)
assert result()(70,60).name() == bg and result()(135,60).name() != bg
a.style = "points"
assert result()(135,60).name() == bg
a.style = "solid"
im = QImage(2,2,QImage.Format_RGBA8888)
im.fill(ink("medical.cyan"))
for i in (0,1):
    im.setPixelColor(i, 1, ink("medical.rose"))
a.texture = im
pixel = result()
assert pixel(135,18).blue() > pixel(135,18).red()
assert pixel(135,130).blue() < pixel(135,130).red()
a.style = "wire"
assert result()(136,52).name() == ink("medical.grid").name()
a.state = "expired"
r = result()
assert r(150,90).red() > r(150,90).blue()
a.mesh = Mesh(ref, np.ones((80001,3)))
assert reference(scene, 1.) is None
print("通过软件曲面深度、纹理、点云、线框和受限状态")
