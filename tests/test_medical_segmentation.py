# -*- coding: utf-8 -*-
"""分割映射、不同网格、数据域笔刷、终止、撤销和三维查看。"""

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
from InstructionX_UIKit.medical import SegmentationLayer

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


grid = FrameRef(replace(ref, key="grid"), np.zeros((44, 58), np.uint16),
                Geometry(np.eye(4), "LPS", "mm", "source"))
affine = np.eye(4)
affine[0, 3] = 2.
a = np.zeros((44, 58), np.uint8)
a[4, 3] = 7
m = FrameRef(replace(ref, key="mask"), a, Geometry(affine, "LPS", "mm", "mask"))
mask = Segmentation(m, (Segment(7, "first"), Segment(20, "second")))
host = ImageViewport(controls=False)
host.set_document(grid)
host.set_controls(False, captions=False)
layer = SegmentationLayer(host)
mapping = SpatialMapping(grid.ref, m.ref, np.eye(4), 1, True)
layer.set_document(mask, mapping.inverse())
layer.set_brush("paint", diameter=26.)
expose(host, 510, 392)
pos = host.image_to_view(5, 4)
assert not layer.available and layer.index_at(pos) is None
layer.set_mapping(mapping)
assert layer.available and layer.index_at(pos) == (3, 4, 0)
layer.set_color(7, QColor(25, 205, 227))
layer.set_display("fill", opacity=1.)
settle()
assert color_at(host, pos) == (25, 205, 227)
layer.set_segment_visible(7, False)
settle()
assert color_at(host, pos) == (0, 0, 0)
layer.set_segment_visible(7, True)
layer.select_segment(20)
changes = []
layer.mask_patch_created.connect(changes.append)
start = host.image_to_view(11, 22).toPoint()
end = host.image_to_view(25, 23).toPoint()
QTest.mousePress(host, Qt.LeftButton, pos=start)
QTest.mouseMove(host, end)
QTest.mouseRelease(host, Qt.LeftButton, pos=end)
assert len(changes) == 1 and changes[0].segment == 20
assert changes[0].ref == m.ref and not changes[0].before.any()
assert layer.edits.value((15, 22, 0)) == 20 and layer.edits.statistics(20)["count"] > 14
assert layer.undo().action == "undo" and np.array_equal(layer.edits.snapshot().samples, a)
layer.redo()
layer.set_read_only(True)
assert layer.undo() is None
layer.set_read_only(False)
layer.set_brush("erase")
QTest.mouseClick(host, Qt.LeftButton, pos=end)
assert layer.edits.value((23, 23, 0)) == 0 and len(changes) == 4
host.set_view(rotation=21., zoom=1.35, flip=(True, False))
assert layer.index_at(host.image_to_view(24, 19)) == (22, 19, 0)
QTest.mousePress(host, Qt.LeftButton, pos=start)
host.set_document(replace(grid, ref=replace(ref, revision=2)))
QTest.mouseRelease(host, Qt.LeftButton, pos=end)
assert not layer.available and len(changes) == 4
layer.set_document(replace(mask, pixel_reference=grid.ref))
assert not layer.available
host.set_document(grid)
assert layer.available and layer.index_at(host.image_to_view(3, 4)) == (3, 4, 0)
layer.detach()
assert not layer.available
dispose(host)

host = MprView(layout="axial")
host.set_document(vol)
unit = SegmentationLayer(host)
mask = Segmentation(Volume(replace(ref, key="second"), np.zeros_like(vol.voxels), geo),
                    tuple(Segment(i+1, str(i+1)) for i in range(32)))
unit.set_document(mask, SpatialMapping(vol.ref, mask.grid.ref, np.eye(4), 1, True))
unit.select_segment(32)
unit.set_brush("paint", diameter=18.)
host.set_angles(21, 11, 17)
point = vol.geometry.to_world((10, 9, 5))
host.set_position(point)
expose(host, 342, 280)
assert unit.available and unit.index_at(host.world_to_view("axial", point)) == (10, 9, 5)
QTest.mouseClick(host, Qt.LeftButton, pos=host.world_to_view("axial", point).toPoint())
assert unit.edits.value((10, 9, 5)) == 32 and not mask.samples.any()
shared = unit.edits
second = VolumeView(controls=False)
second.set_document(vol)
other = SegmentationLayer(second)
other.set_document(shared, SpatialMapping(vol.ref, mask.grid.ref, np.eye(4), 1, True))
unit.mask_patch_created.connect(other.refresh)
if native:
    expose(second, 356, 286)
    assert second.backend == "rhi" and second.render_info()["layer_bytes"] > 0
assert other.available and other.undo() is None
unit.undo()
assert shared.statistics(32)["count"] == 0
unit.redo()
host.set_projection("mean", 2.)
assert unit.index_at(QPointF(12, 13)) is None
unit.clear()
assert not unit.available and unit.edits is None
dispose(second)
dispose(host)
print("通过：异网格、旋转、像素绑定、局部笔刷、切片联动三维、撤销与受限状态", app.platformName())
