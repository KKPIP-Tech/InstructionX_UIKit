# -*- coding: utf-8 -*-
"""检查刚体变换约束、方向、最长间隔和逐点去畸变。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from InstructionX_UIKit.spatial import CloudBlock, Pose, TransformTree, TransformSample


def main():
    move = TransformSample("map", "odom", 100, Pose((8., -3., 0.)), True)
    arm = TransformSample("base", "lidar", 0, Pose((1., 0., 0.)), True)
    a = TransformSample("odom", "base", 10, Pose())
    b = TransformSample("odom", "base", 40, Pose((3., 0., 0.), (0., 0., 1., 0.)))
    tree = TransformTree([move, a, b, arm], gap_ns=30)
    targets = [[9, -3, 0], [9.5, -2, 0], [10, -3, 0]]
    pts = CloudBlock.from_xyz("a", np.zeros((3, 3)), frame_id="lidar", time_offset_ns=[-15, 0, 15],
                              deskewed=False)
    result = tree.deskew(pts, 25)
    assert result.frame_id == "map" and result.deskewed
    assert np.allclose(result.world_xyz(), targets)
    for stamp, expected in zip((10, 25, 40), targets):
        m = tree.matrix("lidar", stamp)
        assert np.allclose(m[:3, 3], expected)
        np.testing.assert_allclose(Pose.from_matrix(m).matrix(), m, atol=1.e-10)
    for stamp in (9, 41):
        with np.testing.assert_raises(ValueError):
            tree.matrix("lidar", stamp)
    reverse = TransformSample("lidar", "odom", 0, Pose())
    for samples in [[a, arm, reverse], [a, a], [b, a], [move, reverse]]:
        with np.testing.assert_raises(ValueError):
            TransformTree(samples)
    for fn in [lambda: Pose(rotation=(0.,)*4), lambda: Pose.from_matrix(np.zeros((4, 4))),
               lambda: Pose.from_matrix(np.diag((1., -1., 1., 1.))),
               lambda: tree.matrix("missing", 0),
               lambda: TransformTree([a, b], gap_ns=15).matrix("base", 30),
               lambda: TransformTree([a, b, arm, move], gap_ns=15).deskew(pts, 25)]:
        with np.testing.assert_raises(ValueError):
            fn()
    for i in range(60):
        q = np.random.default_rng(i).normal(size=4)
        m = Pose(rotation=q).matrix()
        np.testing.assert_allclose(Pose.from_matrix(m).matrix(), m, atol=1.e-10)
    print("[通过] 四元数插值和矩阵、链式变换、缺帧拒绝及逐点采样对齐")


if __name__ == "__main__":
    main()
