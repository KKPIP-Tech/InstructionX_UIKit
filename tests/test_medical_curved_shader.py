# -*- coding: utf-8 -*-
"""曲面体采样的设备画面和分片基准。"""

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
from InstructionX_UIKit.medical import DocumentRef, Geometry, Volume, SourceToken, MedicalError

token = SourceToken("target", 1)
ref = DocumentRef(token, "grid")
geo = Geometry(np.diag([.5, .8, 1., 1.]), "LPS", "mm", "affine")
z, y, x = np.indices((16, 20, 24))
a = (x*7+y*10+z*18-300).astype(np.int16)
vol = Volume(ref, a, geo)
native = app.platformName() not in ("minimal", "offscreen", "minimalegl")

from InstructionX_UIKit.medical import ArchPath
from InstructionX_UIKit.medical._render.curved import CurvedScene, axial, plane, slab, Strip
from InstructionX_UIKit.medical._render.view import View
from InstructionX_UIKit.medical._render.sections import Grid
from InstructionX_UIKit.medical._render.sampling import draw_scene
from PySide6.QtGui import QImage
from types import SimpleNamespace

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


grid = Grid(vol)
t = np.linspace(0., 1., 256)**1.5
path = ArchPath(ref, np.column_stack((1+9*t, 2+4*t*t, t*0+6.)), (0.,0.,1.), 1)
rejects(lambda: slab(grid, 1., "plane"), "section.mode")
rejects(lambda: slab(grid, 5000., "mean"), "volume.steps")


class Preview(View):
    _preferred = "rhi"
    mode = "mean"

    def _layer(self):
        strip = Strip(QRectF(200,0,440,180), grid, path, 8., self.mode, *slab(grid, 2., self.mode))
        sections = [axial(grid, QRectF(0,0,200,180), path)]
        for i,d in enumerate(np.linspace(0, path.length, 16)):
            c, n = path.sample(d)
            sections.append(plane(i, grid, QRectF(i*40,180,40,80), c, 4*n, -path.up*8))
        return CurvedScene(vol, (strip,*sections), (640,260), -12., 480., True, False)

    def _paint(self, p):
        draw_scene(p, self._layer(), self.devicePixelRatioF())

    def _overlay(self, p):
        pass


def pixels(w):
    img = w.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4).copy()


w = Preview()
soft = Preview(backend="raster")
for v in (w,soft):
    expose(v,640,260)
if native:
    assert w.backend == "rhi" and not w.render_info()["failure"], w.render_info()
uploaded = w.render_info()["uploaded_bytes"]
for mode in ("mean","mip","minip"):
    for v in (w,soft):
        v.mode = mode
        v._refresh()
    settle(80)
    layer = w._layer()
    assert len(layer.uniforms(SimpleNamespace(isYUpInNDC=lambda: False), 0)) == layer.uniform_size
    image, reference = pixels(w), pixels(soft)
    assert image.shape == reference.shape and image.std() > 18
    diff = np.abs(image.astype(float)-reference)
    assert diff.mean() < 1.3 and np.quantile(diff,.98) < 3, (mode,diff.mean(),np.quantile(diff,.98))
    assert w.render_info()["uploaded_bytes"] == uploaded
    print("通过 展开及 16 横断面", mode, w.backend, np.round(diff.mean(), 3))
assert (uploaded == a.nbytes) if native else True
for v in (w,soft):
    dispose(v)
