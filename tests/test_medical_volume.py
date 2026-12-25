# -*- coding: utf-8 -*-
"""三维相机、极值、角点裁剪与显式资源受限。"""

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

from InstructionX_UIKit.medical import VolumeView
from InstructionX_UIKit.medical._render.view import ink

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



w = VolumeView()
w.set_document(vol)
states, boxes = [], []
w.camera_changed.connect(states.append)
w.crop_changed.connect(boxes.append)
w.set_camera(angles=(17, 11, -15), zoom=.8)
step = w.camera()["step"]
w.set_crop(((.1, .94), (.15, .96), (.09, .83)))
if native:
    expose(w, 870, 520)
else:
    w.resize(870, 520)
r = w._region()
point = r.center()
assert len(w.crop_handles()) == 8
hit = w.pick(point)
assert hit is not None and np.allclose(w.project(hit["world"]).toTuple(), point.toTuple())
w.set_opacity(0)
assert not w.pick(point)
w.set_opacity(.9)
w.set_mode("minip")
low = w.pick(point)
w.set_mode("mip")
high = w.pick(point)
assert high["value"] > low["value"]
w.set_transfer([(0., ink("medical.image"), 0.),
                (1., ink("medical.volumeHigh"), .7)], interpolation="smooth")
w.set_camera(angles=(25, 17, -50), perspective=False, zoom=.77)
w.set_window(5, 850.)
assert len(w.transfer()["points"]) == 2 and w.camera()["step"] == step
before = w.crop()
rejects(lambda: w.set_crop(((.2, .1), (0., 1.), (0., 1.))), "volume.crop")
rejects(lambda: w.set_sampling(step=1.e-10), "volume.steps")
assert before == w.crop()
if native:
    settle()
    assert w.backend == "rhi" and w._surface.state.upload_count == 1
    assert len(w._tracks) == 8
    pt = w.crop_handles()[0].toPoint()
    QTest.mousePress(w, Qt.LeftButton, pos=pt)
    QTest.mouseRelease(w, Qt.LeftButton, pos=pt+QPointF(14, 22).toPoint())
    assert before != w.crop()
    assert len(boxes) > 1
    assert not w.grab().isNull()
w.set_controls(False)
w.reset_view()
assert w.camera()["step"] == step and w.crop() == ((0., 1.),)*3
w.clear()
assert not w.volume and not w.crop_handles()
dispose(w)
w = VolumeView(max_bytes=1024)
limit = []
w.resource_limited.connect(limit.append)
rejects(lambda: w.set_document(vol), "volume.budget")
assert limit == ["volume.budget"] and w._layer() is None
dispose(w)
print("通过 三维相机、投影、源点拾取、角点与受限", app.platformName())
