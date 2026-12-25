# -*- coding: utf-8 -*-
"""真实三维采样、薄结构和透明拾取。"""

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
from InstructionX_UIKit.medical import DocumentRef, Geometry, Volume, SourceToken, MedicalError

token = SourceToken("target", 1)
ref = DocumentRef(token, "grid")
matrix = np.diag([.5, .8, 1., 1])
matrix[:3, 3] = (5., 8., -1.)
matrix[0, 2] = .125
geo = Geometry(matrix, "LPS", "mm", "affine")
z, y, x = np.indices((16, 20, 24))
a = (x*7+y*10+z*18-300).astype(np.int16)
vol = Volume(ref, a, geo, dimensions={"reference": "space"}, slope=2, intercept=-16)
native = app.platformName() not in ("minimal", "offscreen", "minimalegl")

from InstructionX_UIKit.medical._render.sections import Grid, VolumeScene
from InstructionX_UIKit.medical._render.rays import RayBox
from InstructionX_UIKit.medical._render.sampling import draw_scene
from InstructionX_UIKit.medical._render.view import View
from InstructionX_UIKit.medical._render.device import shader
from InstructionX_UIKit.medical._render.view import ink

assert shader("sections.frag").isValid()
grid = Grid(vol)
rect = QRectF(0, 0, 186, 144)
class Host(View):
    _preferred = "rhi"
    scene = None

    def _layer(self):
        return self.scene

    def _paint(self, p):
        draw_scene(p, self.scene, self.devicePixelRatioF())


w = Host()
errors = []
for i, mode in enumerate(("composite", "mip", "minip", "composite")):
    ray = RayBox(grid, rect, mode=mode, angles=(15., -28., 11.), shade=i == 3, perspective=i != 0,
                 crop=((.12, .91), (.1, .9), (0., 1.)))
    scene = VolumeScene(vol, (ray,), (186, 144), 0, 1240)
    w.scene = scene
    if native:
        if not w.isVisible():
            expose(w, 186, 144)
        w._refresh()
        settle(32)
        img = w.grab().toImage()
        assert w.backend == "rhi", w.render_info()
    for u, v in ((.42, .52), (.5, .5), (.58, .62), (.46, .57), (.81, .95)):
        pos = QPointF(u*rect.width(), v*rect.height())
        hit = ray.pick(scene, pos)
        if hit is not None:
            assert np.allclose(ray.project(hit["world"]).toTuple(), pos.toTuple())
        if native:
            x, y = int(u*img.width()), int(v*img.height())
            uv = np.asarray([(x+.5)/img.width(), (y+.5)/img.height()])
            expected = ray.render(scene, *uv)
            if not np.isfinite(expected).all():
                expected = np.array(ink("medical.image").getRgbF()[:3])
            got = img.pixelColor(x, y).getRgb()[:3]
            diff = np.abs(np.rint(np.clip(expected, 0, 1)*255)-got)
            errors.append(diff.max())
            assert diff.max() <= 3, (mode, uv, got, expected, diff)
    assert ray.pick(scene, rect.center()) is not None
    assert ray.pick(scene, rect.topLeft()) is None
if native:
    assert w._surface.state.upload_count == 1
    print("通过 彩色累积、最大最小强度、旋转裁剪和拾取", len(errors), "点，最大通道差", max(errors))
dispose(w)
voxels = np.zeros((24, 24, 24), np.uint16)
voxels[:, 9, :] = 1
thin = Volume(ref, voxels, Geometry(np.eye(4), "LPS", "mm", "scale"))
grid = Grid(thin)
ray = RayBox(grid, rect, angles=(0., 0., 0.), mode="mip")
scene = VolumeScene(thin, (ray,), (186, 144), .5, 1., False)
assert ray.pick(scene, rect.center())["value"] == 1.
cut = RayBox(grid, rect, angles=(0., 0., 0.), mode="mip", crop=((0., 1.), (.5, 1.), (0., 1.)))
assert cut.pick(scene, rect.center())["value"] == 0.
blank = RayBox(grid, rect, opacity=0.)
assert blank.pick(scene, rect.center()) is None
print("通过 单体素层、透明拾取与裁剪", app.platformName())
