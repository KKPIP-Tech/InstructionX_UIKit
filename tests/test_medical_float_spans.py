# -*- coding: utf-8 -*-
"""浮点体按原始精度裁空段，不向整数纹理上传浮点极值。"""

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
from dataclasses import replace
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render import block_index as blocks
from InstructionX_UIKit.medical._render.device import shader
from InstructionX_UIKit.medical._render.rays import RayBox
from InstructionX_UIKit.medical._render.sections import Grid, VolumeScene
from InstructionX_UIKit.medical._render.screen_spans import screen_spans


def wait(predicate):
    t = monotonic()+8.
    while not predicate() and monotonic() < t:
        settle(10)
        sleep(.005)
    assert predicate()


assert shader("sections_spans.frag").isValid()
data = np.zeros((115, 107, 97), np.float32)
data[5:110, 9:89, 32] = .000636
data[81, 80, 47] = .006434
data[10, 12, 36] = -.001254
data[0, 0, 0] = data[-1, -1, -1] = .00101
for x in (np.nan, np.inf, -np.inf):
    test = data.copy()
    test[24, 51, 47] = x
    assert blocks.build(test, Event()) is None
signed = blocks.build(data, Event())
assert signed is not None and signed.dtype == np.float32 and not signed.flags.writeable
assert blocks.edge_for(data) == 16
for pos in np.ndindex(signed.shape[:3]):
    sample = data[tuple(slice(max(0, n*16-1), (n+1)*16+1) for n in pos)]
    assert tuple(signed[pos]) == (sample.min(), sample.max())
affine = np.array([[.4, 0., .21, 0.], [0., .39, 0., 0.], [0., 0., .53, 0.], [0., 0., 0., 1.]])
ref = m.DocumentRef(m.SourceToken("grid", 1), "first")
vol = m.Volume(ref, data, m.Geometry(affine, "LPS", "mm", "affine"))
grid = Grid(vol)
ray = RayBox(grid, QRectF(0, 0, 350, 232))
scene = VolumeScene(vol, (ray,), (350, 232), .0011, .0022)
assert scene.block_values() is None
grid.bounds = signed
assert scene.block_values() is signed
spans = screen_spans(scene)
assert spans is not None and 0 < np.count_nonzero(spans > 4095) < spans.size
assert screen_spans(replace(scene, parts=(RayBox(grid, ray.rect, perspective=True),))) is None
print("通过 浮点体极值、非有限值回退、原精度索引与分区表")
if app.platformName() in ("offscreen", "minimal", "minimalegl"):
    sys.exit(0)


class Isolated(m.VolumeView):
    def _overlay(self, painter):
        """单独比对体投影，不包含界面文字和方片。"""


def pixels():
    image = v.grab().toImage()
    assert not image.isNull() and image.depth() == 32
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).copy()


v = Isolated(controls=False)
v.set_document(vol)
v.set_camera(perspective=False)
v.set_window(.0011, .0022)
expose(v, 346, 248)
if v.backend != "rhi":
    assert not v.render_info()["failure"]
    dispose(v)
    sys.exit(0)
wait(lambda: v._grid.bounds is not None)
assert np.array_equal(v._grid.bounds, signed)
settle(45)
if v._surface.state.blocks_unavailable:
    assert not v.render_info()["failure"] and not v.render_info()["block_index"]
    assert np.ptp(pixels()[..., :3])
    print("当前设备不可用分区着色器，验证逐点采样回退")
    dispose(v)
    sys.exit(0)
assert v.render_info()["block_index"], v.render_info()
first = v.render_info()
total = maximum = differing = 0
for item in (vol, replace(vol, ref=replace(ref, key="second"), slope=-.83, intercept=.000012)):
    if item is not vol:
        v.set_document(item)
        wait(lambda: v._grid.bounds is not None)
    v.set_window(.00095 if item.slope>0 else -.00095, .0019, invert=item.slope < 0)
    v.set_crop(((.03, .92), (.05, .94), (.1, .98)))
    for mode in ("composite", "mip", "minip"):
        v.set_mode(mode)
        for i, a in enumerate(((0., 0., 0.), (18., 57., 99.), (-21., 80., 184.), (33., -90., 0.))):
            v.set_camera(angles=a, pan=(18., -7.), perspective=bool(i%2))
            settle(12)
            indexed = pixels()
            info = v.render_info()
            assert info["block_index"] == (i%2 == 0), info
            with patch.object(VolumeScene, "block_values", return_value=None):
                v._refresh()
                settle(12)
                reference = pixels()
                assert not v.render_info()["block_index"]
            assert v.render_info()["uploaded_bytes"] == info["uploaded_bytes"]
            diff = np.abs(indexed.astype(int)-reference)
            maximum = max(maximum, int(diff.max()))
            differing += int(np.any(diff, axis=-1).sum())
            total += diff.shape[0]*diff.shape[1]
            assert diff.max() <= 1, (mode, a, diff.max(), np.unravel_index(diff.argmax(), diff.shape))
    assert v._surface.state.upload_count == (1 if item is vol else 2)
assert v.render_info()["block_upload_bytes"] == first["block_upload_bytes"] == 0
assert v._surface.state.block_texture is None and v._surface.state.span_buffer is not None
print("通过 原始与分块逐像素比对", total, "差异像素", differing, "最大通道差", maximum)
dispose(v)
