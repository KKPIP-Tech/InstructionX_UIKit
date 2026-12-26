# -*- coding: utf-8 -*-
"""方向标尺与视口绑定、翻转和未知方向降级。"""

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

from dataclasses import replace
import numpy as np
from InstructionX_UIKit.medical import (
    DocumentRef, FrameRef, Geometry, ImageViewport, SourceToken, frame_image,
)

token = SourceToken("target", 1)
ref = DocumentRef(token, "a")
geo = Geometry(np.diag([.5, .8, 2, 1]), "LPS", "mm", "affine")
a = np.arange(-2048, 2048, dtype=np.int16).reshape(64, 64)
frame = FrameRef(ref, a, geo, window=(-100, 8192), slope=2, intercept=-100,
                 photometric="MONOCHROME1", unit="u")
frames = [frame, replace(frame, ref=replace(ref, key="b"), pixels=a[::-1])]
native = app.platformName() not in ("minimal", "offscreen", "minimalegl")

from InstructionX_UIKit.medical import OrientationLayer

w = ImageViewport(controls=False)
layer = OrientationLayer(w, badges=True, length=10.)
seen = []
layer.orientation_changed.connect(seen.append)
expose(w)
assert not layer.state()["valid"]
w.set_document(frames)
state = layer.state()
assert state["ref"] == ref and state["ruler_visible"]
assert state["marks"] == ("R", "L", "A", "P")
w.set_view(zoom=1.5, flip=(True, False))
assert seen[-1]["marks"] == ("L", "R", "A", "P")
assert abs(seen[-1]["pixels"]/state["pixels"]-1.5) < 1e-7
w.set_view(rotation=90)
assert seen[-1]["marks"] == ("A", "P", "R", "L")
w.set_frame_index(1)
assert seen[-1]["ref"] == frames[1].ref
w.set_document(replace(frame, geometry=replace(geo, space="RAS")))
assert seen[-1]["marks"] == ("L", "R", "P", "A")
w.set_texts({"leftLetter": "left"})
assert layer.state()["marks"][0] == "left"
w.set_document(replace(frame, geometry=replace(geo, space="frame")))
assert seen[-1]["ruler_visible"] and not seen[-1]["directions_visible"]
layer.set_parts(ruler=False)
assert not seen[-1]["ruler_visible"]
layer.set_parts()
layer.set_caption("A")
w.set_document(replace(frame, geometry=Geometry()))
assert not seen[-1]["valid"] and not seen[-1]["marks"] and seen[-1]["pixels"] is None
w.set_document(frame)
settle()
assert not native or w.backend == "rhi"
layer.detach()
assert w._axis is None and not w._layers
baseline = len(seen)
w.set_view(rotation=180)
assert len(seen) == baseline
w.add_layer(layer)
layer.set_visible(False)
assert not seen[-1]["directions_visible"]
dispose(w)
print("通过 镜像后方向与长度、同帧换算、受限情况和卸载")
