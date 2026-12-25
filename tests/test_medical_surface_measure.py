# -*- coding: utf-8 -*-
"""三维标注、测量与实窗兼容。"""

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
from tempfile import TemporaryDirectory
from demo.manual.examples import lessons
from InstructionX_UIKit.medical import (
    DocumentRef, SourceToken, MedicalError, Mesh, MeshPatch, MeshView, SurfaceMeasureLayer,
)
from PySide6.QtCore import QThreadPool

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref = DocumentRef(SourceToken("surface", 7), "sample")
mesh = Mesh(ref, [[0, 0, 0], [3, 0, 0], [0, 4, 0], [3, 4, 0], [0, 0, 1], [0, 4, 1]],
            [[0, 1, 2], [1, 3, 2], [0, 2, 4], [2, 5, 4]], partition="one")
w = MeshView()
layer = SurfaceMeasureLayer(w)
w.set_document(mesh)
expose(w, 970, 532)
results = []
layer.measurement_changed.connect(results.append)
expected = "raster" if app.platformName() in ("offscreen", "minimal") else "rhi"


def p(x, y):
    return w.project("one", (x, y, 0)).toPoint()


def click(pt):
    QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, pt)
    settle(15)


def flush():
    for _ in range(2):
        assert QThreadPool.globalInstance().waitForDone(2000)
        settle(30)
    assert w.backend == expected, w.render_info()


def a(i, x, y, z):
    return dict(partition="one", face=i, barycentric=(x, y, z))


click(p(.3, .4))
click(p(2.7, 3.6))
flush()
m = layer.measurement()
assert len(m["path"]) >= 3 and m["value"] > m["direct"] > 3.9
assert m["mode"] == "path" and not m["unit"] and not m["calibration"]
initial = layer.export_json()
key = m["key"]
w.set_camera(angles=(9., -16., 15.))
flush()
assert layer.measurement()["value"] == m["value"]
w.reset_view()
settle()
QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p(.3, .4))
QTest.mouseMove(w, p(.82, .6))
QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p(.82, .6))
flush()
assert layer.measurement()["revision"] == 1
assert layer.export_json() != initial
QTest.keyClick(w, Qt.Key_Z, Qt.ControlModifier)
flush()
assert layer.export_json() == initial
layer.redo()
assert layer.measurement()["revision"] == 1
layer.undo()
layer.add("angle", [a(0, 0, 1, 0), a(0, 1, 0, 0), a(0, 0, 0, 1)])
assert layer.measurement()["value"] == 90.
layer.add("section", [a(0, .5, .5, 0), a(0, 0, .5, .5), a(2, .25, .5, .25)])
flush()
assert layer.measurement()["value"] > 0.
layer.set_read_only(True)
rejects(lambda: layer.remove(key), "surface.readonly")
layer.import_json(initial)
flush()
assert layer.export_json() == initial
layer.set_read_only(False)
layer.set_mode("point")
QTest.keyClick(w, Qt.Key_Up, Qt.ShiftModifier)
QTest.keyClick(w, Qt.Key_Return)
flush()
assert layer.measurement()["mode"] == "point"
QTest.keyClick(w, Qt.Key_Delete)
assert len(layer.annotations()) == 1
w.set_document(replace(mesh, faces=mesh.faces[::-1]))
rejects(lambda: layer.import_json(initial), "surface.digest")
assert not layer.annotations()
w.set_document(replace(mesh, unit="mm", calibration="test", scale=2.))
rejects(lambda: layer.import_json(initial), "surface.unit")
layer.import_json(initial, recalibrate=True)
flush()
assert layer.measurement()["unit"] == "mm" and layer.measurement()["value"] == 2*m["value"]
w.set_document(mesh)
layer.import_json(initial)
w.freeze()
new = replace(mesh, ref=replace(ref, revision=1))
w.apply_patch(MeshPatch(ref, new), ready=False)
flush()
assert layer.issues()[key] == "surface.stale" and layer.measurement()["value"] is None
rejects(layer.export_json, "surface.stale")
w.commit_patch("one", new.ref)
w.follow_latest()
assert layer.issues()[key] == "surface.reference"
assert layer.measurement()["value"] is None
w.set_document(replace(mesh, faces=None))
assert "path" not in layer.modes()
rejects(lambda: layer.set_mode("path"), "surface.faces")
layer.add("distance", [dict(partition="one", vertex=j) for j in (1, 2)])
assert layer.measurement()["value"] == 5.
w.resize(446, 300)
theme.set_mode("dark")
flush()
click(w._buttons["panel"][0].center().toPoint())
flush()
assert w._side
layer.detach()
w.set_document(mesh)
assert not layer.annotations() and not w._has_layer()
w.add_layer(layer)
layer.import_json(initial)
dispose(w)
flush_result = QThreadPool.globalInstance().waitForDone(2000)
assert flush_result
example = lessons()["medical_surface_measure"]
namespace = {"__name__":"example"}
exec(example.source(runnable=True), namespace)
with TemporaryDirectory() as root:
    w = namespace["medical_surface_measure"](root=root)
    expose(w)
    assert not w.view.partitions() and not w.view.measure.annotations()
    dispose(w)
print("通过 曲面层拾取、拖动、读数、两种长度、剖面、键盘、历史、冻结、导入和窄屏", expected)
