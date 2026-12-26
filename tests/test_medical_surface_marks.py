# -*- coding: utf-8 -*-
"""曲面源版本与真实长度。"""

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
    DocumentRef, SourceToken, MedicalError, Mesh, MeshView, encode_annotations, decode_annotations,
)
from InstructionX_UIKit.medical._surface_marks import SurfaceBinding

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref = DocumentRef(SourceToken("scan", 1), "part", parser="stl")
mesh = Mesh(ref, [[0, 0, 0], [3, 0, 0], [0, 4, 0], [1, 1, 1]], [[0, 1, 2], [0, 1, 3]])
a = dict(partition="", face=0, barycentric=(0., 1., 0.))
b = dict(partition="", face=0, barycentric=(0., 0., 1.))
w = MeshView()
w.set_document(mesh)
links = SurfaceBinding(w)
line = links.create("distance", [a, b])
assert links.read(line)["value"] == 5. and not links.read(line)["unit"]
saved = encode_annotations([line])
w.set_camera(angles=(55., 120., 34.), zoom=3.8)
w.set_offset("", (22., -17., -4.))
assert links.read(line)["value"] == 5.
scaled = replace(mesh, unit="mm", calibration="explicit", scale=2., space="local")
w.set_document(replace(scaled, space=""))
rejects(lambda: links.verify(line), "surface.unit")
calibrated = links.calibrated(line)
result = links.read(calibrated)
assert result["value"] == 10. and result["unit"] == "mm" and calibrated.revision == 1
assert links.read(decode_annotations(encode_annotations([calibrated]))[0]) == result
w.set_document(scaled)
rejects(lambda: links.calibrated(line), "surface.reference")
w.set_document(replace(mesh, faces=mesh.faces[::-1]))
links.purge()
rejects(lambda: links.verify(line), "surface.digest")
rejects(lambda: links.calibrated(line), "surface.digest")
w.set_document(replace(mesh, ref=replace(ref, revision=1)))
rejects(lambda: links.verify(line), "surface.reference")
w.set_document(mesh)
assert links.verify(decode_annotations(saved)[0]) == ((3., 0., 0.), (0., 4., 0.))
rejects(lambda: links.create("path", [a, dict(partition="", vertex=2)]), "surface.faces")
w.invalidate_partition("")
rejects(lambda: links.read(line), "surface.stale")

other = replace(scaled, partition="x", ref=replace(ref, key="second"))
c = dict(b, partition="x")
w.set_document([scaled, other])
rejects(lambda: links.create("distance", (a, c)), "surface.registration")
pose = np.eye(4)
pose[0, 3] = 6.
w.set_document([scaled, other], registered=["", "x"], poses={"x":pose}, offsets={"x": (10, 2, 44)})
pair = links.create("distance", (a, c))
assert links.read(pair)["value"] == 8.
rejects(lambda: links.create("path", (a, c)), "surface.faces")
w.set_pose("x", np.eye(4), registered=True)
rejects(lambda: links.read(pair), "surface.pose")
dispose(w)
print("通过 曲面源绑定、标尺重算、模型重排、配准、显示偏移与三维 JSON")
