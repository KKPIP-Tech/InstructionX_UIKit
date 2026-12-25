# -*- coding: utf-8 -*-
"""单通道离散纹理、设备修订和部分体素更新。"""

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
from PySide6.QtGui import QColor
from InstructionX_UIKit.medical import (
    ImageViewport, MprView, VolumeView, FrameRef, Segmentation, Segment, MaskEdits, SpatialMapping,
)
from dataclasses import replace


def color_at(w, p):
    im = w.grab().toImage()
    ratio = im.devicePixelRatio()
    return im.pixelColor(round(p.x()*ratio), round(p.y()*ratio)).getRgb()[:3]

from InstructionX_UIKit.medical._layer import Layer
from InstructionX_UIKit.medical._render.mask_pass import mask_pass


class Attached(Layer):
    def __init__(self, host, edits):
        super().__init__()
        self.edits = edits
        self.alpha = .8
        self.style = "fill"
        host.add_layer(self)

    def _attachment(self, base):
        return mask_pass(self.parent(), base, np.eye(4), self.edits,
                         ((self.edits.mask.segments[0].number, QColor(246, 13, 92).name()),),
                         self.style, self.alpha, 1.)

    def _paint_reference(self, p, base):
        from InstructionX_UIKit.medical._render.registered import paint_tiles
        layer = self._attachment(base)
        for part in layer.parts:
            paint_tiles(p, part, self.parent().devicePixelRatioF(), layer.sample)

    def _draw(self, p, rect):
        pass


for code in (7, 516):
    frame = FrameRef(ref, np.zeros((80, 96), np.uint8), geo)
    mask = Segmentation(replace(frame, ref=replace(ref, key="mask")), (Segment(code, "one"),))
    e = MaskEdits(mask)
    host = ImageViewport(controls=False)
    host.set_document(frame)
    unit = Attached(host, e)
    unit.alpha = 1.
    expose(host, 440, 268)
    point = host.image_to_view(48, 40)
    before = host.render_info()
    assert color_at(host, point) == (0, 0, 0)
    targets = [(i, j, 0) for i in range(47, 50) for j in range(39, 42)]
    patch = e.paint(targets, code, expected=e.revision)
    host._refresh()
    settle()
    assert color_at(host, point) == (246, 13, 92), (color_at(host, point), host.render_info())
    if native:
        assert host.backend == "rhi" and host.render_info()["layer_uploads"] == 2
        assert host.render_info()["uploaded_bytes"]-before["uploaded_bytes"] == 9*(1 if code == 7 else 2)
    unit.style = "outline"
    host._refresh()
    settle()
    assert color_at(host, point) == (0, 0, 0)
    unit.style = "both"
    e.undo()
    host._refresh()
    settle()
    assert color_at(host, point) == (0, 0, 0)
    dispose(host)

for host in (MprView(layout="axial"), VolumeView(controls=False)):
    host.set_document(vol)
    sphere = np.zeros_like(a, dtype=np.uint16)
    sphere[5:11, 6:13, 8:17] = 301
    grid = Volume(replace(ref, key="labels"), sphere, geo)
    e = MaskEdits(Segmentation(grid, (Segment(301, "a"),)))
    unit = Attached(host, e)
    unit.alpha = 1.
    if native:
        expose(host, 368, 236)
    else:
        host.resize(100, 80)
    if isinstance(host, MprView):
        host.set_angles(4., 1., -7.)
        host.set_pan("axial", 10., -10.)
    else:
        host.set_box_visible(False)
        host.set_camera(angles=(12., 3., 25.), perspective=True)
    if native:
        settle()
        assert host.backend == "rhi", host.render_info()
        im = host.grab().toImage()
        assert not im.isNull()
        mid = QPointF(host.width()/2+6, host.height()/2+5)
        assert color_at(host, mid) == (246, 13, 92), color_at(host, mid)
    layer = unit._attachment(host._layer())
    part = layer.parts[0]
    center = geo.to_world((12., 9., 8.))
    pos = host.world_to_view("axial", center) if isinstance(host, MprView) else host.project(center)
    x = np.array([[(pos.x()-part.rect.x())/part.rect.width()]])
    y = np.array([[(pos.y()-part.rect.y())/part.rect.height()]])
    out = layer.sample(part, x, y)
    assert np.allclose(out[0, 0]*255, (246, 13, 92, 255)), out
    dispose(host)
print("通过：单通道标签、三种视口、斜面、透视、区域更新与设备字节", app.platformName())
