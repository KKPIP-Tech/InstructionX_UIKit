# -*- coding: utf-8 -*-
"""保守分块、原始与加速路径的最终像素及资源所有权。"""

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
from InstructionX_UIKit.medical._render.device import Resources, shader
from InstructionX_UIKit.medical._render.rays import RayBox
from InstructionX_UIKit.medical._render.sections import Grid, VolumeScene


def check_index(a):
    result = blocks.build(a, Event())
    assert not result.flags.writeable and result.dtype == a.dtype
    size = blocks.EDGE
    assert result.shape[:3] == tuple((n+size-1)//size for n in a.shape)
    for pos in np.ndindex(result.shape[:3]):
        cube = tuple(slice(max(0, n*size-1), (n+1)*size+1) for n in pos)
        actual = a[cube]
        assert tuple(result[pos]) == (actual.min(), actual.max()), pos
    return result


def wait(predicate):
    t = monotonic()+8.
    while not predicate() and monotonic() < t:
        settle(10)
        sleep(.005)
    assert predicate()


assert shader("sections.frag").isValid() and shader("sections_blocks.frag").isValid()
stop = Event()
stop.set()
data = np.full((115, 107, 97), -2048, np.int16)
data[5:110, 9:89, 32] = 230
data[81, 80, 47] = 32000
data[7, 8, 15] = 31999
data[8, 7, 16] = -31000
data[11, 6, 0] = -32768
data[-1, -1, -1] = 32767
assert blocks.build(data, stop) is None
assert blocks.shape_for(data.astype(np.float64)) is None
assert blocks.shape_for(data.astype(np.int32)) is None
assert blocks.shape_for(np.broadcast_to(np.int16(0), (4096, 4096, 4096))) is None
assert blocks.shape_for(data[:2]) is None
# 在线程池中尚未开始的任务不能把旧来源一直保留到下一次实际调度。
import gc
from weakref import ref
doc = m.Volume(m.DocumentRef(m.SourceToken("work", 1), "x"), data.copy(),
               m.Geometry(np.eye(4), "LPS", "mm", "affine"))
alive = ref(doc.voxels)
completed = []
work = blocks._Work(Grid(doc), Event(), lambda stop, value: completed.append(value))
del doc
gc.collect()
assert alive() is None
work.run()
assert completed == [None]
signed = check_index(data)
check_index(data.view(np.uint16))
check_index(data.astype(np.uint8))
affine = np.array([[.4, 0., .21, 0.], [0., .39, 0., 0.], [0., 0., .53, 0.], [0., 0., 0., 1.]])
ref = m.DocumentRef(m.SourceToken("grid", 1), "first")
vol = m.Volume(ref, data, m.Geometry(affine, "LPS", "mm", "affine"))
grid = Grid(vol)
ray = RayBox(grid, QRectF(0, 0, 350, 232))
scene = VolumeScene(vol, (ray,), (350, 232), 165., 480.)
assert scene.block_values() is None
grid.bounds = signed
assert scene.block_values() is signed
assert replace(scene, center=-5000.).block_values() is None
assert replace(scene, invert=True).block_values() is None
resources = Resources()
with patch.object(Resources, "_block_bindings", side_effect=ValueError("shader")) as make:
    resources._blocks(None, None, signed)
    resources._blocks(None, None, signed)
    assert make.call_count == 1 and not resources.blocks_active and resources.blocks_unavailable
resources.release()
assert not resources.blocks_unavailable and resources.block_data is None
print("通过 非整块尺寸、插值邻接、单体素、端点值、取消、密集体回退与两份着色器包")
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
v.set_window(165., 480.)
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
    print("当前设备不可用 RG16 三维索引，验证逐点采样回退")
    dispose(v)
    sys.exit(0)
assert v.render_info()["block_index"], v.render_info()
first = v.render_info()
total = maximum = differing = 0
for item in (vol, replace(vol, ref=replace(ref, key="second"), slope=-.83, intercept=12.)):
    if item is not vol:
        v.set_document(item)
        wait(lambda: v._grid.bounds is not None)
    v.set_window(10., 620., invert=item.slope < 0)
    v.set_crop(((.03, .92), (.05, .94), (.1, .98)))
    for mode in ("composite", "mip", "minip"):
        v.set_mode(mode)
        for i, a in enumerate(((0., 0., 0.), (18., 57., 99.), (-21., 80., 184.), (33., -90., 0.))):
            v.set_camera(angles=a, pan=(18., -7.), perspective=bool(i%2))
            settle(12)
            indexed = pixels()
            info = v.render_info()
            assert info["block_index"], info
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
assert v.render_info()["block_upload_bytes"] == 2*signed.nbytes == first["block_upload_bytes"]*2
print("通过 原始与分块逐像素比对", total, "差异像素", differing, "最大通道差", maximum)
v.set_document(vol)
v.set_document(replace(vol, voxels=-data))
v.clear()
assert v._grid is None
wait(lambda: v._blocks._active is None)
assert v._blocks._pending is None
v.set_document(vol)
wait(lambda: v._grid.bounds is not None)
assert np.array_equal(v._grid.bounds, signed)
v.on_ui_deactivated()
dispose(v)
v = Isolated(controls=False, max_bytes=data.nbytes+4096)
v.set_document(vol)
assert v._blocks._active is None and v._grid.bounds is None
dispose(v)
v = Isolated()
v.set_document(vol)
assert v._blocks._active is None and v._blocks._pending is v._grid
v.clear()
assert v._blocks._pending is None
expose(v, 326, 230)
v.set_document(vol)
stop = v._blocks._active
assert stop is not None
v.on_ui_deactivated()
assert stop.is_set()
wait(lambda: v._blocks._active is None)
assert v._blocks._pending is v._grid and v._grid.bounds is None
v.on_ui_activated()
wait(lambda: v._grid.bounds is not None)
v.set_document(vol)
stop = v._blocks._active
assert stop is not None
dispose(v)
assert stop.is_set()
settle(25)

v = m.MprView(layout="axial")
v.set_document(vol)
expose(v, 466, 338)
assert v._blocks._active is None and v._blocks._pending is None
v.set_layout("grid")
stop = v._blocks._active
assert stop is not None
v.set_layout("axial")
assert stop.is_set() and v._blocks._pending is None
wait(lambda: v._blocks._active is None)
assert v._grid.bounds is None
v.hide()
v.set_layout("grid")
assert v._blocks._active is None and v._blocks._pending is v._grid
v.show()
wait(lambda: v._grid.bounds is not None)
assert np.array_equal(v._grid.bounds, signed)
dispose(v)
print("通过 同尺寸换源、隐藏延迟、切面取消、停用恢复、销毁、索引预算与主纹理复用")
