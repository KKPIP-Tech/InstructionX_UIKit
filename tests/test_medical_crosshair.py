# -*- coding: utf-8 -*-
"""跨视口交点、事务回环、键盘吸附与参考空间。"""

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

from InstructionX_UIKit.medical import (
    CrosshairLayer, FrameRef, ImageViewport, MprView, OrientationLayer, ViewLink,
)

views = [MprView(layout="linked") for _ in range(3)]
views.append(ImageViewport(controls=False))
group = ViewLink()
events = []
group.dispatched.connect(events.append)
for view in views[:-1]:
    view.set_document(vol)
views[-1].set_document(FrameRef(ref, a[0], geo, dimensions={"reference": "space"}))
layers = [CrosshairLayer(view, link=group, key=str(i)) for i, view in enumerate(views)]
ts = [[] for _ in views]
for layer, trace in zip(layers, ts):
    layer.position_changed.connect(trace.append)
axis = OrientationLayer(views[0], length=4.)
expose(views[0], 634, 358)
assert axis.state()["marks"] == ("R", "L", "A", "P")
assert axis.state()["valid"]
events.clear()
point = geo.to_world((11.8, 8.9, 0))
assert layers[0].set_position(point)
assert all(len(history) == 1 for history in ts), list(map(len, ts))
assert len(events) == 1 and len(events[0]["delivered"]) == 3
assert len({trace[0]["transaction"] for trace in ts}) == 1
for layer in layers:
    assert not layer.accept_position(events[0])
    assert np.allclose(layer.position()["index"], (12, 9, 0))
layers[0].set_mode("locked")
QTest.keyClick(views[0], Qt.Key_Right)
assert len(events) == 1
layers[0].set_mode("snap")
QTest.keyClick(views[0], Qt.Key_Right)
assert np.allclose(layers[0].position()["index"], (13, 9, 0))
QTest.keyClick(views[0], Qt.Key_PageDown)
assert np.allclose(layers[0].position()["index"], (13, 9, 1))
assert np.allclose(layers[-1].position()["index"], (13, 9, 0))
before = len(ts[1])
layers[1].set_mode("locked")
layers[0].center()
assert len(ts[1]) == before
views[2].set_document(replace(vol, dimensions={"reference": ""}))
baseline = layers[2].position()["world"]
layers[0].set_position(geo.to_world((2, 2, 2)))
assert baseline == layers[2].position()["world"]
assert not layers[0].accept_position(dict(events[-1], origin="other",
                                         ref=replace(ref, token=SourceToken("target", 0))))
layers[2].detach()
assert not views[2]._crosshair
axis.detach()
assert views[0]._axis is None
views[0].reset_view()
assert np.allclose(layers[0].position()["index"], (12, 10, 8))
assert not views[0].grab().isNull()
assert not native or views[0].backend == "rhi"
for view in views:
    dispose(view)
print("通过 四窗口同一事务、未知参考隔离、键盘吸附和角标卸载", app.platformName())
