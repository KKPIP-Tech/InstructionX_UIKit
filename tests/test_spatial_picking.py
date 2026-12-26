# -*- coding: utf-8 -*-
"""按整批双精度投影检查大点云候选筛选，覆盖分块边界、旋转和裁剪。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))



from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from InstructionX_UIKit.spatial import Camera, CloudBlock, SpatialScene, upright
from InstructionX_UIKit.spatial.picking import pick_clouds
from InstructionX_UIKit.spatial.render import CloudDraw


def reference(cam, item, pos, frame, radius, dpr):
    axes = np.asarray(cam.basis)
    shift = axes @ (item.origin-cam.center)
    shift[:2] -= ((pos[0]-.5*cam.width)/cam.scale, (.5*cam.height-pos[1])/cam.scale)
    xyz = item.block.xyz @ (axes @ item.rotation).T + shift
    extent = np.max(np.abs(xyz[:, :2]*cam.scale), axis=1)
    inside = extent <= frame.diameter/(2*dpr)
    hit = np.flatnonzero((inside | (extent <= radius)) & (np.abs(xyz[:, 2]-frame.middle) <= frame.far))
    if not len(hit):
        return None
    d2 = np.square(xyz[hit, :2]*cam.scale).sum(axis=1)
    i = np.lexsort((hit, d2, -xyz[hit, 2], np.where(inside[hit], 0., d2)))[0]
    return item.block.source_id(hit[i])


def main():
    rng = np.random.default_rng(881)
    xyz = rng.uniform(-3., 3., size=(66579, 3))
    xyz[[65535, 65536, -1]] = [(0, 0, 1), (0, 0, 1.2), (0, 0, 2)]
    block = CloudBlock("cloud", xyz, source_ids=np.arange(len(xyz))[::-1])
    scene = SpatialScene(clouds=(block,))
    pose = np.eye(4)
    pose[:3, :3] = upright(.413, 1.02)
    pose[:3, 3] = 1.e8, -3.e7, 5.e6
    item = CloudDraw.make(block, pose)
    home = Camera(1920, 1080, target=tuple(pose[:3, 3]))
    frame = SimpleNamespace(diameter=2., far=4., middle=0., clouds=(item,), camera_revision=14, revision=8, stamp_ns=0)
    hits = 0
    for i in range(24):
        cam = replace(home.orbit(41*i, -37*i), zoom=(.1, 1., 90., 2000.)[i % 4])
        frame.camera = cam
        frame.far = .6 if i % 5 == 0 else 4.
        dpr = (1., 1.25, 1.5)[i % 3]
        p = cam.project(item.world((65535, 65536, -1, 9031)[i % 4]))
        pos = (p[0]+(i % 3-1)/dpr, p[1])
        expected = reference(cam, item, pos, frame, 2., dpr)
        hit = pick_clouds(scene, frame, pos, 2., dpr)
        assert (hit.source_id if hit else None) == expected
        hits += bool(hit)
    assert hits >= 19
    print("[通过] 24 组投影逐点对照、分段、原始行号、深度和多倍率")


if __name__ == "__main__":
    main()
