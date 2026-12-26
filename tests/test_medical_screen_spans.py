# -*- coding: utf-8 -*-
"""屏幕分区必须覆盖每个可见体块，无法证明时走完整射线。"""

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
from itertools import product
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render import block_index as blocks, screen_spans as ss
from InstructionX_UIKit.medical._render.rays import RayBox
from InstructionX_UIKit.medical._render.sections import Grid, VolumeScene


def project_boxes(ray, boxes, step, spans):
    """独立用世界坐标投影所有块的八角，逐块检查整个投影矩形及深度。"""
    edge = blocks.edge_for(ray.grid.volume.voxels)
    corners = np.asarray(list(product((0., 1.), repeat=3)))
    points = ((boxes[:, None, :]+corners[None])*edge-.5).reshape(-1, 3)
    world = ray.grid.volume.geometry.to_world(points)-ray.center
    px = (.5+ray.offset[0]+world @ ray.right/ray.width)*ss.WIDTH
    py = (.5+ray.offset[1]+world @ ray.down/ray.height)*ss.HEIGHT
    pz = 2048.+world @ ray.aim/step
    coords = np.stack((px, py, pz), axis=-1).reshape(-1, 8, 3)
    lo, hi = np.floor(coords.min(1)).astype(int), np.ceil(coords.max(1)).astype(int)
    for (x, y, z), (xx, yy, zz) in zip(lo, hi):
        if x >= ss.WIDTH or y >= ss.HEIGHT or xx <= 0 or yy <= 0:
            continue
        tile = spans[max(y, 0):yy, max(x, 0):xx].astype(int)
        assert tile.size and np.all(tile % 4096 <= z) and np.all(tile // 4096 >= zz)


rng = np.random.default_rng(8351)
ref = m.DocumentRef(m.SourceToken("spans", 1), "material")
affine = np.array([[.39, 0., .09, 5.], [.14, -.45, 0., 3.], [0., .05, .53, -37.], [0., 0., 0., 1.]])
data = np.full((117, 105, 99), -2048, np.int16)
data[0, 0, 0] = data[-1, -1, -1] = 3000
data[43:49, 24:58, 55] = 950
data[48, 62, 8:89] = 640
vol = m.Volume(ref, data, m.Geometry(affine, "LPS", "mm", "affine"))
rect = QRectF(10, 21, 880, 415)
dev = SimpleNamespace(isYUpInNDC=lambda: False)
for i, (mode, negative, inverted) in enumerate(product(("composite", "mip", "minip"),
                                                        (False, True), (False, True))):
    high = (not negative) != inverted if mode == "composite" else (not negative) == (mode == "mip")
    sample = replace(vol, slope=-1.23 if negative else 1.13, intercept=-5., voxels=data if high else -data)
    grid = Grid(sample)
    grid.bounds = blocks.build(sample.voxels, Event())
    active = np.stack(np.nonzero(grid.bounds[..., 1] > 500 if high else grid.bounds[..., 0] < -500)[::-1], axis=1)
    for j in range(7):
        ray = RayBox(grid, rect, mode=mode, angles=rng.uniform(-180., 180., 3), zoom=rng.uniform(.35, 4.5),
                     pan=rng.uniform(-88., 88., 2), focus=grid.volume.geometry.to_world((35., 51., 72.)))
        scene = VolumeScene(sample, (ray,), (900, 480), 30., 420., invert=inverted)
        spans = ss.screen_spans(scene)
        assert spans is not None and spans.nbytes == 12288 and spans.dtype == np.float32
        assert spans.min() >= 0 and spans.max() < 2**24 and np.all(spans == np.floor(spans))
        project_boxes(ray, active, ray.step, spans)
        old = grid._span_cells[2]
        assert np.array_equal(spans, ss.screen_spans(scene)) and grid._span_cells[2] is old
        params = np.frombuffer(scene.uniforms(dev, 0, blocks=True, spans=True), np.float32)
        assert params[14] == 8 and params[15] == np.float32(ray.focal)
    assert ss.screen_spans(replace(scene, parts=(RayBox(grid, rect, perspective=True),))) is None
    assert ss.screen_spans(replace(scene, parts=(ray, ray))) is None
    assert ss.screen_spans(replace(scene, parts=())) is None
    assert ss.screen_spans(replace(scene, center=1.e40)) is None
    with patch.object(ss, "_MAX_CELLS", 1):
        assert ss.screen_spans(replace(scene, center=48.)) is None
    with patch.object(np.linalg, "inv", side_effect=np.linalg.LinAlgError):
        assert ss.screen_spans(scene) is None
    grid.bounds = None
    assert ss.screen_spans(scene) is None
print("通过 倾斜仿射、非整块、正负标度、反色、三类投影、84 组连续视角与保守回退")
