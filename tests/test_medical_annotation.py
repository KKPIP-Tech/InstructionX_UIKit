# -*- coding: utf-8 -*-
"""二维手柄、源值统计、重开和权限。"""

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

from time import sleep
from InstructionX_UIKit.medical import AnnotationLayer, MedicalError
def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



w = ImageViewport()
layer = AnnotationLayer(w)
w.set_document(frames)
expose(w, 920, 512)
events, stats = [], []
layer.annotations_changed.connect(events.append)
layer.statistics_ready.connect(stats.append)
p = lambda x, y: w.image_to_view(x, y).toPoint()
QTest.mousePress(w, Qt.LeftButton, pos=p(4, 5))
QTest.mouseRelease(w, Qt.LeftButton, pos=p(24, 5))
key = layer.selection()
assert key and abs(layer.measurement(key)["value"]-10.) < .2
assert layer.hit_test(w.image_to_view(4, 5)) == (key, 0)
layer.set_tool("select")
QTest.mousePress(w, Qt.LeftButton, pos=p(24, 5))
QTest.mouseMove(w, p(34, 5))
QTest.mouseRelease(w, Qt.LeftButton, pos=p(34, 5))
assert abs(layer.measurement(key)["value"]-15.) < .2
assert layer.undo() and layer.redo() and layer.undo()
layer.edit(key, locked=True)
rejects(lambda: layer.remove(key), "annotation.locked")
layer.edit(key, locked=False)
layer.remove(key)
assert layer.undo()
shape = [(22, 23), (32, 23), (32, 34), (22, 34)]
roi = layer.add("polygon", shape)
layer.edit(roi, points=[(x+1, y+1) for x, y in shape])
for i in range(80):
    sleep(.01)
    settle(10)
    if stats:
        break
assert len(stats) == 1 and stats[0]["revision"] == 1
assert stats[0]["statistics"]["count"] == 132
w.set_view(zoom=1.15, rotation=32, flip=(True, False))
w.set_window(0, 10)
assert layer.hit_test(w.image_to_view(26, 30))[0] == roi
data = layer.export_json()
layer.set_annotations([])
layer.import_json(data)
assert layer.export_json() == data
assert np.isclose(layer.measurement(roi)["value"], 44.)
w.set_frame_index(1)
assert not layer.items() and len(layer.unresolved()) == 2 and layer.measurement(roi) is None
rejects(lambda: layer.export_json(), "annotation.unresolved")
assert layer.export_json(include_unresolved=True) == data
w.set_frame_index(0)
assert len(layer.items()) == 2
layer.set_read_only()
rejects(lambda: layer.add("point", [(4, 6)]), "annotation.readonly")
layer.set_read_only(False)
layer.add("text", [(23, 20)], text="X")
layer.set_tool("angle")
for pt in ((22, 12), (22, 24), (10, 24)):
    QTest.mouseClick(w, Qt.LeftButton, pos=p(*pt))
assert len(layer.items()) == 4
for kind in ("point", "polyline", "arrow", "rectangle", "ellipse"):
    layer.add(kind, [(10, 10)] if kind == "point" else [(4, 6), (28, 27)])
settle()
if native:
    assert w.backend == "rhi", w.render_info()
assert not w.grab().isNull()
layer.detach()
assert not w._layers and w._markup is None
w.add_layer(layer)
w.resize(434, 270)
theme.set_mode("dark")
settle()
assert "mark:menu" in w._buttons
layer.add("ellipse", [(2, 1), (61, 63)])
dispose(w)
from PySide6.QtCore import QThreadPool
assert QThreadPool.globalInstance().waitForDone(3000)
print("通过 标注控件、后台换版、编辑、镜像重开及销毁", app.platformName())
