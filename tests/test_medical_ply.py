# -*- coding: utf-8 -*-
"""PLY 点云与带面属性往返，颜色按通道类型解释。"""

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


from struct import pack
import numpy as np
from InstructionX_UIKit.medical import (
    MeshView, SurfaceMeasureLayer, MedicalError, SourceSet, SourceToken, read_mesh,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token = SourceToken("test", 3)
header = (b"ply\nformat %s 1.0\nelement vertex 3\nproperty uchar blue\nproperty float ny\n"
          b"property float y\nproperty ushort red\nproperty float x\nproperty float nz\n"
          b"property float nx\nproperty float z\nproperty uchar green\nproperty float alpha\n"
          b"element face %d\nproperty list uchar int vertex_indices\nend_header\n")
rows = [(0, 0, 0, 65535, 0, 1, 0, 0, 0, 1), (0, 0, 0, 0, 3, 1, 0, 0, 255, 1),
        (255, 0, 4, 0, 0, 1, 0, 0, 0, .5)]
data = b"".join((" ".join(map(str, row))+"\n").encode() for row in rows)
ascii_ply = header % (b"ascii", 1)+data+b"3 0 1 2\n"


def read(raw):
    return read_mesh(SourceSet({"p": raw}), token, partition="p")


w = MeshView(controls=False)
layer = SurfaceMeasureLayer(w)
expose(w, 740, 540)
for mode, endian in ((b"ascii", ""), (b"binary_little_endian", "<"), (b"binary_big_endian", ">")):
    for face in (1, 0):
        body = b"".join(pack(endian+"BffHffffBf", *r) for r in rows) if endian else data
        if face:
            body += pack(endian+"B3i", 3, 0, 1, 2) if endian else b"3 0 1 2\n"
        mesh = read(header % (mode, face)+body)
        w.set_document(mesh)
        w.set_mode("points")
        settle()
        assert ("path" in layer.modes()) == bool(face)
        if not face:
            rejects(lambda: layer.set_mode("path"), "surface.faces")
        assert np.array_equal(mesh.vertices, [[0,0,0], [3,0,0], [0,4,0]])
        for j in range(3):
            hit = w.pick(w.project("p", mesh.vertices[j]))
            assert hit["vertex"] == j and hit["normal"] == (0., 0., 1.)
            assert hit["color"][:3] == tuple(np.eye(3)[j])
            assert hit["color"][3] == (.5 if j == 2 else 1.)
        layer.add("distance", [dict(partition="p", vertex=j) for j in (1, 2)])
        assert layer.measurement()["value"] == 5. and not layer.measurement()["unit"]
        if face:
            w.set_mode("solid")
            hit = w.pick(w.project("p", (1., 4./3., 0)))
            assert hit["face"] == 0 and np.allclose(hit["color"][:3], 1./3.)
        assert not w.render_info()["failure"]
for old, new, code in [(b"0 0 255 1", b"0 0 256 1", "mesh.color"),
                       (b"65535", b"-1", "mesh.color"),
                       (b"float ny", b"float intensity", "mesh.normal"),
                       (b"ushort red", b"ushort temp", "mesh.color"),
                       (b"0.5", b"nan", "mesh.color")]:
    assert old in ascii_ply
    rejects(lambda: read(ascii_ply.replace(old, new)), code)
try:
    read(ascii_ply[:-2]+b"7\n")
except MedicalError as error:
    assert error.code == "mesh.index" and error.candidates == (0,)
else:
    raise AssertionError("坏面未拒绝")
dispose(w)
print("通过 PLY 三种表示、独立通道量程、点云禁用沿面、法向与三顶点拾取", app.platformName())
