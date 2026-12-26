# -*- coding: utf-8 -*-
"""与软件逐样本拾取独立核对点中射线的结果。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from dataclasses import replace

import numpy as np
from PySide6.QtCore import QPointF, QRectF
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render.rays import RayBox
from InstructionX_UIKit.medical._render.sampling import scalar
from InstructionX_UIKit.medical._render.sections import Grid, VolumeScene


def verify(ray, scene, x, y):
    point = QPointF(x, y)
    u = np.asarray((point.x()-ray.rect.x())/ray.rect.width())
    v = np.asarray((point.y()-ray.rect.y())/ray.rect.height())
    pos = ray.render(scene, u, v, pick=True)
    hit = ray.pick(scene, point)
    if pos is None:
        assert hit is None
    else:
        index = pos*ray.grid.shape-.5
        assert hit and hit["mode"] == ray.mode and hit["step"] == ray.step
        np.testing.assert_allclose(hit["index"], index, atol=1.e-10, rtol=0)
        assert abs(hit["value"]-float(scalar(scene.source, pos, scene.linear))) < 1.e-8
        assert (ray.project(hit["world"])-point).manhattanLength() < 1.e-7


ref = m.DocumentRef(m.SourceToken("unit", 1), "voxel")
geo = m.Geometry(np.array([[.7, 0., .13, 0.], [0., .9, 0., 5.],
                           [0., 0., .54, 2.], [0., 0., 0., 1.]]), "RAS", "mm", "affine")
a = np.full((29, 26, 21), -54., np.float32)
a[5:20, 10:20, 7:12] = 50.
a[:, 12:13, :] = 74.
a[0, ...] = np.nan
a[-7:-5] = np.nan
a[8:10, 3, 12:14] = 74.
vol = m.Volume(ref, a, geo, slope=-1.02, intercept=4.)
rect = QRectF(13., 21., 392., 320.)
cases = 0
for mode in ("composite", "mip", "minip"):
    for linear in (True, False):
        for perspective in (True, False):
            for interpolation in (("linear", "step", "smooth") if mode == "composite" else ("linear",)):
                grid = Grid(vol)
                ray = RayBox(grid, rect, angles=(-21., 80., 184.), zoom=1.12,
                             mode=mode, perspective=perspective, interpolation=interpolation,
                             pan=(-14.5, 15.), crop=((.05, .97), (.06, .99), (.2, 1.)), step=.377)
                scene = VolumeScene(vol, (ray,), (425, 362), 0., 176., invert=True, linear=linear)
                for x, y in ((64., 54.), (207., 133.), (181., 224.), (153., 158.), (197., 201.)):
                    verify(ray, scene, x, y)
                    cases += 1
                assert ray.pick(scene, QPointF()) is None

# 同值极值保留靠近观察者的第一个样本，全无效和全透明均无命中。
for raw in (np.full_like(a, 67.), np.full_like(a, np.nan)):
    grid = Grid(replace(vol, voxels=raw))
    for mode in ("mip", "minip", "composite"):
        ray = RayBox(grid, rect, angles=(0., 0., 0.), mode=mode, opacity=0.)
        scene = VolumeScene(grid.volume, (ray,), (425, 362), -42., 120.)
        verify(ray, scene, 209., 181.)
        assert (ray.pick(scene, rect.center()) is None) == (mode == "composite" or np.isnan(raw[0, 0, 0]))
        cases += 1
print("通过", cases, "条点选射线与逐点累积对照，覆盖投影、尾段、首个并列值及无效源")
