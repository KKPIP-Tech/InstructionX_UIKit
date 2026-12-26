# -*- coding: utf-8 -*-
"""数字孪生部件树的姿态来源、关节范围和共享网格。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from math import pi
import numpy as np
from InstructionX_UIKit.spatial import (
    Entity, FrameMeta, Joint, MeshAsset, Pose, Sensor, SpatialScene, SpatialFrame, TransformTree,
)
from InstructionX_UIKit.spatial.twin import _transform_parts


def main():
    mesh = MeshAsset("m", np.eye(3), [[0, 1, 2]])
    a = Entity("a", tracked=True, mesh_id="m", sensor=Sensor(2., pi))
    b = Entity("b", parent="a", joint=Joint("revolute", (0, 0, 1), (-pi, pi)), mesh_id="m")
    c = Entity("c", parent="b", joint=Joint("prismatic", (1, 0, 0)), mesh_id="missing")
    scene = SpatialScene(entities=(c, b, a), meshes=(mesh,))
    assert scene.entities == (a, b, c)
    frame = SpatialFrame(FrameMeta(), 0, 0, pose=Pose((2, 1, 0)), joint_values={"b": pi, "c": 3.})
    tree = TransformTree(())
    parts = _transform_parts(scene, frame.pose, tree, 0, {}, frame.joint_values)
    assert parts[0].mesh is parts[1].mesh and parts[2].missing
    assert np.allclose(parts[-1].transform[:3, 3], [-1, 1, 0])
    assert not mesh.vertices.flags.writeable and not mesh.faces.flags.writeable
    for fn in [lambda: replace(frame, part_poses={"a": Pose()}),
               lambda: replace(scene, entities=(a, c)), lambda: replace(scene, entities=(a, a)),
               lambda: replace(scene, entities=(replace(b, parent="c"), c)),
               lambda: _transform_parts(scene, frame.pose, tree, 0, {}, {"b": 4.}),
               lambda: replace(mesh, faces=[[0, 2, 3]]),
               lambda: replace(mesh, vertices=[[0, 2, np.inf]])]:
        with np.testing.assert_raises(ValueError):
            fn()
    print("[通过] 部件顺序、半周旋转、关节限制、来源互斥和缺失资产")


if __name__ == "__main__":
    main()
