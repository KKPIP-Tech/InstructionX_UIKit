# -*- coding: utf-8 -*-
"""三平面空间往返、偏斜体、最大最小和平均厚层采样。"""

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
from InstructionX_UIKit.medical._render.sampling import scalar, draw_scene
from InstructionX_UIKit.medical._render.view import View
from InstructionX_UIKit.medical._render.device import shader

grid = Grid(vol)
world = geo.to_world((9, 12, 6))
assert np.allclose(grid.index(world), (9, 12, 6))
assert scalar(vol, grid.texture(world), False) == a[6, 12, 9]*2.-16
assert np.isclose(scalar(vol, grid.texture(world)), a[6, 12, 9]*2.-16, rtol=0, atol=1.e-10)
for i in range(3):
    try:
        Grid((replace(vol, geometry=Geometry()), replace(vol, dimensions={"irregular": True}),
              replace(vol, frame_keys=("a", "b")))[i])
    except MedicalError:
        pass
    else:
        raise AssertionError("接受了未核验的体")
assert shader("sections.vert").isValid() and shader("sections.frag").isValid()


class Host(View):
    _preferred = "rhi"
    scene = None

    def _layer(self):
        return self.scene

    def _paint(self, p):
        if self.scene is not None:
            draw_scene(p, self.scene, self.devicePixelRatioF())


w = Host()
w.resize(360, 264)
err = []
for mode in ("plane", "mip", "minip", "mean"):
    panels = []
    for i, name in enumerate(("axial", "coronal", "sagittal", "axial")):
        r = QRectF((i%2)*180, (i//2)*132, 180, 132)
        s = grid.section(name, r, world, mode=mode, angles=(15, -23, 13) if i == 3 else (0, 0, 0),
                         thickness=4)
        assert np.allclose(s.world(s.screen(world)), world)
        panels.append(s)
    w.scene = VolumeScene(vol, tuple(panels), (360, 264), 0, 1100.)
    if not w.isVisible():
        expose(w, 360, 264)
    w._refresh()
    settle()
    pic = w.grab().toImage()
    dpr = w.devicePixelRatioF()
    assert not native or w.backend == "rhi", w.render_info()
    for s in panels:
        for u in (.32, .49, .56, .64):
            for v in (.42, .61):
                px, py = int((s.rect.x()+180*u)*dpr), int((s.rect.y()+132*v)*dpr)
                local_x = np.asarray(((px+.5)/dpr-s.rect.x())/180)
                local_y = np.asarray(((py+.5)/dpr-s.rect.y())/132)
                want = s.render(w.scene, local_x, local_y)
                if np.isfinite(want):
                    got = pic.pixelColor(px, py).red()
                    err.append(abs(round(float(want)*255)-got))
    assert max(err) <= 2, (mode, max(err))
if native:
    assert w._surface.state.upload_count == 1 and w.render_info()["uploaded_bytes"] == a.nbytes
print("偏斜体、三分区、斜切与厚层比对", len(err), "点，最大色阶误差", max(err), app.platformName())
dispose(w)
