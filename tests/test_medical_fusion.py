# -*- coding: utf-8 -*-
"""融合层空间绑定、明暗混合、帧图与体积、透镜边界和源修订。"""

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
from PySide6.QtGui import QColor
from InstructionX_UIKit.medical import (
    ImageViewport, FrameRef, MprView, FusionLayer, SpatialMapping,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def channel(w, pos):
    im = w.grab().toImage()
    d = im.devicePixelRatio()
    return im.pixelColor(round(pos.x()*d), round(pos.y()*d)).red()


for host, doc in ((ImageViewport(controls=False), FrameRef(ref, np.zeros((120, 154), np.uint16), geo)),
                  (MprView(layout="axial"), Volume(ref, np.zeros((3, 76, 112), np.uint16), geo))):
    second_ref = replace(ref, key="other")
    target = (replace(doc, ref=second_ref, pixels=np.full_like(doc.pixels, 255))
              if isinstance(doc, FrameRef) else replace(doc, ref=second_ref, voxels=np.full_like(doc.voxels, 255)))
    host.set_document(doc)
    host.set_window(128., 256.)
    unit = FusionLayer(host)
    signals = []
    unit.blend_changed.connect(signals.append)
    mapping = SpatialMapping(ref, second_ref, np.eye(4), 2, True)
    unit.set_document(target, mapping.inverse(), window=(127.5, 255.))
    expose(host, 506, 370)
    center = QPointF(host.width()/2, host.height()/2)
    pos = center+QPointF(33, 41)
    assert not unit.available and unit.index_at(pos) is None and channel(host, pos) < 10
    unit.set_mapping(mapping)
    settle()
    assert unit.available and unit.index_at(pos)
    if native:
        assert host.backend == "rhi", host.render_info()
    red = channel(host, pos)
    assert 121 < red < 136, (red, host.render_info())
    unit.set_blend("lens", opacity=1.)
    unit.set_lens(radius=82.)
    settle()
    assert channel(host, pos) > 245 and channel(host, center+QPointF(106, 60)) < 10
    QTest.mousePress(host, Qt.LeftButton, pos=center.toPoint())
    QTest.mouseRelease(host, Qt.LeftButton, pos=(center+QPointF(48., -22.)).toPoint())
    assert unit.state()["lens"][0] > .55 and unit.state()["lens"][1] < .47
    unit.set_lens((.5, .5))
    QTest.mousePress(host, Qt.LeftButton, pos=(center+QPointF(82, 0)).toPoint())
    QTest.mouseRelease(host, Qt.LeftButton, pos=(center+QPointF(67, 0)).toPoint())
    assert abs(unit.state()["radius"]-67.) < 1
    unit.set_read_only(True)
    QTest.keyClick(host, Qt.Key_Left, Qt.AltModifier)
    assert unit.state()["lens"] == (.5, .5)
    unit.set_read_only(False)
    unit.set_blend("checker", cell=40)
    settle()
    assert sorted(channel(host, QPointF(x, 156)) for x in (181, 221)) == [0, 255]
    unit.set_blend("tint", tint=QColor(32, 204, 210))
    settle()
    assert abs(channel(host, pos)-32) <= 2
    if isinstance(doc, Volume):
        host.set_angles(11, 7, 15)
        host.set_pan("axial", 2., 3.)
        settle()
        world = host.view_to_world(pos)
        assert np.allclose(unit.index_at(pos), doc.geometry.to_index(world))
    else:
        host.set_view(zoom=1.25, rotation=33., flip=(True, False))
        settle()
        assert np.allclose(unit.index_at(pos)[:2], host.view_to_image(pos).toTuple())
    if native:
        assert host.render_info()["layer_uploads"] == 1, host.render_info()
        assert host._surface.state.upload_count == 1
    assert signals[-1]["source"] == ref and signals[-1]["target"] == second_ref
    rejects(lambda: unit.set_mapping(replace(mapping, revision=1)), "mapping.stale")
    assert not unit.available
    unit.set_mapping(mapping)
    host.set_document(replace(doc, ref=replace(ref, revision=1)))
    settle()
    assert not unit.available and not host.render_info()["layer_bytes"]
    host.clear()
    unit.detach()
    assert not unit.available
    dispose(host)
print("通过：叠色、棋盘、透明度、透镜、手柄、双向校验、独立纹理与换源", app.platformName())
