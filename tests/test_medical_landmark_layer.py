# -*- coding: utf-8 -*-
"""真实双视口、500 对点的绑定、拖动、缺端和方向安全。"""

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
from dataclasses import replace
from InstructionX_UIKit.medical import (
    ImageViewport, FrameRef, MprView, LandmarkLayer, LandmarkPair, LandmarkReview, SpatialMapping,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


review = LandmarkReview()
left, right = (ImageViewport(controls=False) for _ in range(2))
A, B = (FrameRef(replace(ref, key=k), np.zeros((176, 202), np.uint8), geo) for k in ("A", "B"))
left.set_document(A)
right.set_document(B)
a = LandmarkLayer(left, review=review, side="left")
b = LandmarkLayer(right, review=review, side="right")
observed = []
b.pair_changed.connect(observed.append)
mapping = SpatialMapping(A.ref, B.ref, np.eye(4), 1, True)
points = tuple(LandmarkPair(str(i), geo.to_world((5+i%25*8, 6+i//25*8, 0)),
                            geo.to_world((6+i%25*8, 7+i//25*8, 0))) for i in range(500))
review.set_document(A, B, points, mapping)
b.set_display("vectors", factor=10)
expose(left, 592, 470)
expose(right, 592, 470)
assert len(review.pairs()) == 500 and np.isclose(review.result("0")["residual"]["distance"], np.hypot(.5, .8))
if native:
    assert left.backend == right.backend == "rhi"
p = right.image_to_view(86, 71).toPoint()
QTest.mousePress(right, Qt.LeftButton, pos=p)
assert review.selected == "210"
QTest.mouseMove(right, p+QPointF(6, 4).toPoint())
QTest.mouseRelease(right, Qt.LeftButton, pos=p+QPointF(13, -12).toPoint())
assert observed and observed[-1]["key"] == "210" and observed[-1]["revision"] >= 1
value = review.result("210")["residual"]["distance"]
b.set_display("overlay")
right.set_view(zoom=1.3, flip=(True, False), rotation=31.)
assert review.result("210")["residual"]["distance"] == value
b.set_read_only(True)
QTest.keyClick(right, Qt.Key_Delete)
assert review.result("210")["complete"]
b.set_read_only(False)
QTest.keyClick(right, Qt.Key_Delete)
assert review.result("210")["right"] is None and not review.result("210")["residual"]
review.set_mapping(mapping.inverse())
assert not review.available and not review.result("1")["residual"]
review.set_mapping(mapping.inverse(), reverse=True)
assert review.available and review.result("1")["residual"]
review.add(LandmarkPair("new"))
QTest.mouseClick(left, Qt.LeftButton, pos=left.image_to_view(96, 166).toPoint())
QTest.mouseClick(right, Qt.LeftButton, pos=right.image_to_view(96, 166).toPoint())
assert review.result("new")["complete"]
rejects(lambda: review.set_mapping(replace(mapping, revision=0)), "mapping.stale")
assert not review.available
review.set_mapping(mapping)
right.set_document(replace(B, ref=replace(B.ref, revision=1)))
assert b._document() is None and b._projection(right.image_rect()) == {}
b.detach()
dispose(right)
dispose(left)
review.clear()
assert not review.pairs() and not review.available
w = MprView(layout="axial")
w.set_document(vol)
v2 = replace(vol, ref=replace(ref, key="other"))
world = geo.to_world((12, 10, 7))
w.set_position(world)
review.set_document(vol, v2, [LandmarkPair("p", world, world)], SpatialMapping(ref, v2.ref, np.eye(4), 2, True))
unit = LandmarkLayer(w, review=review)
expose(w, 366, 252)
pos = w.world_to_view("axial", world).toPoint()
QTest.mousePress(w, Qt.LeftButton, pos=pos)
QTest.mouseRelease(w, Qt.LeftButton, pos=pos+QPointF(16, 0).toPoint())
assert review.result("p")["residual"]["distance"] > 0.
dispose(w)
print("通过：500 对点、方向检查、双窗口拖动和真实残差、键盘、换源和斜面", app.platformName())
