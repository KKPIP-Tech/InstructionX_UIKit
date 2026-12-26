# -*- coding: utf-8 -*-
"""切面、三维插值、网格以及设备重建。真实桌面须显式指定原生 Qt 平台。"""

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
from InstructionX_UIKit.medical import DocumentRef, SourceToken, FrameRef, Volume, Mesh
from InstructionX_UIKit.medical._render.view import View, ink
from InstructionX_UIKit.medical._render.layers import normalized16, bricks, Plane, SurfaceMesh
from InstructionX_UIKit.medical._render.device import shader, capabilities

for name in ("plane.vert", "plane.frag", "volume.frag", "mesh.vert", "mesh.frag"):
    assert shader(name).isValid()
assert list(bricks(7, 5)) == [(0, 3, 0, 4), (3, 6, 2, 7), (6, 7, 5, 7)]
ref = DocumentRef(SourceToken("probe", 1), "shape")
raw = np.array([[-2048, -1024, -1, 0], [1, 512, 1024, 2047]], dtype=">i2")
frame = FrameRef(ref, raw, bits=12, slope=2., intercept=-80)
unsigned = FrameRef(ref, np.array([[0, 10, 32768, 65535]], np.uint16))
assert np.array_equal(normalized16(raw).astype(int) - 32768, raw)
assert np.array_equal(normalized16(unsigned.pixels), unsigned.pixels)
ramp = Plane(frame, -80, 8192)
full = Plane(unsigned, 32767.5, 65535.)
for y in range(2):
    for x in range(4):
        assert ramp.display((x+.5)/4, (y+.5)/2) == raw[y, x]/4096+.5
        assert frame.probe(x, y) == 2 * int(raw[y, x]) - 80
assert np.isnan(ramp.display(-.1, .5))
voxels = np.zeros((3, 2, 4), np.int16)
voxels[1, :, :] = raw
vol = Volume(ref, voxels, slope=frame.slope, intercept=frame.intercept)
middle = Plane(vol, -80, 8192)
half = replace(middle, origin=(0., 0., 1/3), linear=True)
assert half.display(.125, .25) == .25
assert middle.display(.125, .25) == 0
assert replace(middle, origin=(0., 0., .8)).display(.125, .25) == .5
mesh = Mesh(ref, [[-1, 1, 0], [.5, 1, 0], [-1, -.5, 0]], [[0, 1, 2]])
tri = SurfaceMesh(mesh, np.eye(4))


class Probe(View):
    _preferred = "rhi"
    layer = ramp

    def _layer(self):
        return self.layer


def grab(layer):
    w.layer = layer
    w._refresh()
    settle(32)
    assert w.backend == "rhi", w.render_info()
    img = w.grab().toImage()
    assert not img.isNull()
    return img


def compare(layer, tolerance=1):
    img = grab(layer)
    for y in (.1, .25, .75, .85):
        for x in (.125, .375, .625, .875):
            i, j = int(x*img.width()), int(y*img.height())
            value = layer.display((i+.5)/img.width(), (j+.5)/img.height())
            rgb = img.pixelColor(i, j).getRgb()[:3]
            assert max(abs(round(float(value)*255)-c) for c in rgb) <= tolerance, (x, y, rgb, value)


if app.platformName() not in ('minimal', 'minimalegl', 'offscreen'):
    w = Probe()
    expose(w, 320, 160)
    assert w.backend == 'rhi', w.render_info()
    print(capabilities(w._surface.rhi()))
    compare(ramp)
    state = w._surface.state
    assert state.upload_count == 1
    compare(replace(ramp, invert=True, width=2048))
    assert state.upload_count == 1
    compare(full)
    compare(middle)
    compare(half, 2)
    compare(replace(half, origin=(0., 0., .95)))
    w.hide()
    w.rebuild_surface()
    w.show()
    settle()
    compare(half, 2)
    img = grab(tri)
    assert img.pixelColor(25, 25) == ink("text.primary")
    assert img.pixelColor(img.width()-5, img.height()-5) == ink("bg.base")
    state = w._surface.state
    count = state.upload_count
    mirror = replace(tri, transform=np.diag([-1., 1., 1., 1.]))
    assert grab(mirror).pixelColor(25, 25) == ink("bg.base")
    assert count == state.upload_count
    grab(None)
    assert state.uploaded is None and not state.resident_bytes
    dispose(w)
print("切面位深、插值和资源验证通过", app.platformName())
