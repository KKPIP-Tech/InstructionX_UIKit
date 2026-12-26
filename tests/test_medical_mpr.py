# -*- coding: utf-8 -*-
"""多平面共享版本、原值、斜切、单平面和缺标定拒绝。"""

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

from InstructionX_UIKit.medical import MprView
def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



w = MprView()
signals = []
w.plane_changed.connect(signals.append)
w.set_document(vol)
expose(w, 624 if native else 320, 408 if native else 204)
point = (11, 13, 8)
w.set_position(point, space="index")
world = geo.to_world(point)
assert np.allclose(w.position()["world"], world)
assert w.sample_at() == a[8, 13, 11]*2.-16
assert w.sample_at((100., 0., 0.)) is None
w.set_interpolation(False)
for angles in ((0, 0, 0), (11.4, 17, 45), (-15, 22, 4)):
    w.set_angles(*angles)
    w.set_zoom(1.15)
    w.set_pan("sagittal", 1, -3)
    state = w.plane_state()
    assert signals[-1]["revision"] == state["position"]["revision"]
    for name, params in state["planes"].items():
        assert np.allclose(params["origin"], world)
        pos = w.world_to_view(name, world)
        assert w.plane_at(pos) == name
        assert np.allclose(w.view_to_world(pos), world)
        assert np.isclose(np.dot(params["normal"], params["x"]), 0)
    w.set_projection("mean", 2)
    w.set_window(12., 800, invert=True)
    assert w.sample_at() == a[8, 13, 11]*2.-16
w.set_layout("coronal")
assert len(w._layer().parts) == 1
w.reset_view()
assert w.active_plane == "coronal"
w.set_layout("grid")
w.set_interpolation(True)
w.set_position(point, space="index")
if native:
    settle()
    assert w.backend == "rhi" and w._surface.state.upload_count <= 3
pos = w.world_to_view("axial", geo.to_world((10, 8, 8))).toPoint()
QTest.mouseClick(w, Qt.LeftButton, pos=pos)
assert np.allclose(w.position()["index"], (10, 8, 8), atol=.3)
QTest.keyClick(w, Qt.Key_Right)
assert np.allclose(w.position()["index"], (11, 8, 8), atol=.3)
rejects(lambda: w.set_position((-100, 0, 0)), "mpr.bounds")
rejects(lambda: w.set_document(replace(vol, dimensions={"irregular": True})), "volume.geometry")
assert w._layer() is None and w.position() is None
w.set_document(vol)
assert not w._bad
w.clear()
settle()
assert not w.render_info()["resident_bytes"]
dispose(w)
print("通过 三正交、斜切、投影、同版交点、空态与原始强度", app.platformName())
