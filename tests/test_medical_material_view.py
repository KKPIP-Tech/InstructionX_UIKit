# -*- coding: utf-8 -*-
"""材质与几何共用真实索引，仅更改视口着色。"""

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
from struct import pack
from zlib import compress, crc32
import numpy as np

from InstructionX_UIKit.medical import (
    CancelToken, Limits, SourceSet, SourceToken, MedicalError, read_mesh,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

def chunk(name, payload):
    return pack(">I", len(payload)) + name + payload + pack(">I", crc32(name+payload))


def png():
    head = pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)
    data = (b"\0"+bytes((255,0,0))*4+bytes((0,255,0))*4)*4
    data += (b"\0"+bytes((0,0,255))*4+bytes((255,255,0))*4)*4
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", head)+chunk(b"IDAT", compress(data))+chunk(b"IEND", b""))


obj = b"""mtllib ./res/color.mtl
v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
vt 1 1
vt 0 1
vt 0 0
vt 1 0
vn 0 0 1
usemtl coat
f 1/3/1 2/4/1 3/1/1
f 1/3/1 3/1/1 4/2/1
"""
mtl = b"newmtl coat\nKd 1 1 1\nd 1\nmap_Kd pic.png\n"
token = SourceToken("model", 3)
key = "doc/square.obj"
library = "doc/res/color.mtl"
raster = "doc/res/pic.png"


def bundle(source=obj, data=mtl, texture=None, **kwargs):
    return SourceSet({key:source, library:data, raster:png() if texture is None else texture}, **kwargs)


def parse(source, **kwargs):
    return read_mesh(source, token, partition="p", materials=True, **kwargs)

from InstructionX_UIKit.medical import MeshView, SurfaceMeasureLayer
from InstructionX_UIKit.medical._surface_geometry import fingerprint

w = MeshView()
m = parse(bundle())
w.set_document(m)
w.set_materials_visible("p", False)
expose(w, 890, 538)
assert not w.render_info()["failure"]
assert "materials" in w._buttons
layer = SurfaceMeasureLayer(w)
layer.add("distance", [dict(partition="p", vertex=i) for i in (0,2)])
settle()
read = layer.measurement()
assert np.isclose(read["value"], np.sqrt(2)) and not read["unit"]
assert "materials" in w._buttons
QTest.mouseClick(w, Qt.LeftButton, pos=w._buttons["materials"][0].center().toPoint())
settle(52)
info = w.layer_state()["layers"]["p"]
assert info["materials_visible"] and info["texture"] and not info["material_issues"]
assert layer.measurement()["value"] == read["value"] and layer.measurement()["revision"] == read["revision"]
layer.set_visible(False)
settle()
assert not w.render_info()["failure"], w.render_info()


def sample(x, y):
    point = w.project("p", (x, y, 0.))
    pixel = (point*image.devicePixelRatio()).toPoint()
    return tuple(int(c > 152) for c in image.pixelColor(pixel).getRgb()[:3])


uploads = w.render_info()["uploaded_bytes"]
for angle in (0.,90.,180.,270.):
    w.set_camera(angles=(0.,0.,angle))
    settle()
    image = w.grab().toImage()
    colors = [sample(x, y) for y in (.8, .2) for x in (.2, .8)]
    assert colors == [(1,0,0),(0,1,0),(0,0,1),(1,1,0)], (angle,colors)
    assert fingerprint(w.partitions()["p"]) == fingerprint(m)
    assert w.render_info()["uploaded_bytes"] == uploads
for _ in range(2):
    QTest.mouseClick(w, Qt.LeftButton, pos=w._buttons["materials"][0].center().toPoint())
    settle()
    assert w.render_info()["uploaded_bytes"] == uploads
assert w.layer_state()["layers"]["p"]["materials_visible"]
two = obj.replace(b"\nf 1/3/1 3", b"\nusemtl second\nf 1/3/1 3")
pair = parse(bundle(two, b"newmtl coat\nKd 1 0 0\nnewmtl second\nKd 0 0 1\n"))
w.set_document(pair)
settle()
image = w.grab().toImage()
assert sample(.7,.2) == (1,0,0) and sample(.2,.7) == (0,0,1)
for style in ("wire","points","solid"):
    w.set_mode(style)
    settle()
    assert not w.render_info()["failure"]
w.set_document(parse(bundle(data=mtl.replace(b"pic.png",b"../pic.png"))))
settle()
assert w.layer_state()["layers"]["p"]["material_issues"] == ("blocked",)
assert "materials" not in w._buttons
image = w.grab().toImage()
assert sample(.25,.75) == sample(.75,.25)
assert w.pick(w.project("p", (.4,.7,0.)))["face"] == 1
w.set_document(None)
settle()
assert not w.render_info()["resident_bytes"]
if app.platformName()=="windows":
    assert w.backend == "rhi"
print("通过 OBJ 四象限、四向旋转、切换不重传、单色降级、分面颜色和原始锚点", w.backend)
dispose(w)
