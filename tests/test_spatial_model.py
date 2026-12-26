# -*- coding: utf-8 -*-
"""点数组所有权、原始行号和整份地图更新的一致性。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
import numpy as np
from InstructionX_UIKit.spatial import CloudBlock, FrameMeta, SceneDelta, SpatialScene


def main():
    xyz = np.array([[1e8, 0., 0.], [float("nan"), 3., 4.], [1e8+.02, 0., 0.]])
    rgb = np.full((3, 3), 255, np.uint8)
    pts = CloudBlock.from_xyz("a", xyz, rgb=rgb, source_offset=501,
                              label=[2, 3, 4], ring=[3, 4, 5], time_offset_ns=[0, 2, 3])
    assert pts.invalid_count == 1 and pts.source_id(1) == 503
    assert pts.time_offset_ns.tolist() == [0, 3] and pts.label.tolist() == [2, 4]
    assert pts.ring.tolist() == [3, 5] and pts.xyz.dtype == np.float32
    assert np.max(np.abs(pts.world_xyz()-xyz[[0, 2]])) < 1.e-8
    xyz[:] = 0
    rgb[:] = 0
    assert pts.origin[0] == 1e8 and pts.rgb.min() == 1 and pts.xyz[1, 0] > .019
    with np.testing.assert_raises(ValueError):
        pts.xyz.flags.writeable = True
    for args in [dict(xyz=[[0, 1]]), dict(xyz=xyz, label=[1]),
                 dict(xyz=xyz, intensity=[1, 2]), dict(xyz=xyz, origin=(1, 2, np.nan))]:
        with np.testing.assert_raises(ValueError):
            CloudBlock.from_xyz("bad", **args)
    meta = FrameMeta(source="s", session="t")
    scene = SpatialScene(meta, 100, 2, [pts])
    patch = SceneDelta(2, 3, 101, meta, clouds=(replace(pts, revision=1),))
    newer = patch.apply(scene)
    assert newer.revision == 3 and scene.revision == 2 and scene.clouds[0] is pts
    for change in (dict(epoch=4), dict(clock_id="c"), dict(meta=FrameMeta()),
                   dict(base_revision=1), dict(revision=2), dict(clouds=(pts,)),
                   dict(remove=("b",)), dict(stamp_ns=0)):
        with np.testing.assert_raises(ValueError):
            replace(patch, **change).apply(scene)
        assert scene.revision == 2 and scene.clouds == (pts,)
    assert not SceneDelta(2, 3, 101, meta, remove=("a",)).apply(scene).clouds
    print("[通过] 点块所有权、坏点索引、通道对齐、大坐标及原子修订")


if __name__ == "__main__":
    main()
