# -*- coding: utf-8 -*-
"""地图增量只复用不可变坐标和固定零件，逐项测量时间、跟踪、TF 与缓存边界。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace

import numpy as np
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import (
    Camera, CloudBlock, Entity, FrameMeta, Joint, MeshAsset, Pose, SceneDelta, SpatialFrame,
    SpatialScene, TransformSample,
)


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView(backend="raster")
    v.resize(580, 330)
    v.show()
    app.processEvents()
    a = CloudBlock.from_xyz("fixed", [[2., 1., 0.]])
    b = CloudBlock.from_xyz("updated", [[3., 1., 0.]])
    c = CloudBlock.from_xyz("local", [[1., 1., 0.]], frame_id="tool")
    mesh = MeshAsset("part", np.eye(3), [[0, 1, 2]])
    frame = Entity("mount", pose=Pose((-2., 0., 0.)))
    solid = Entity("solid", mesh_id="part", parent="mount")
    child = Entity("slide", parent="solid", joint=Joint("prismatic", (1., 0., 0.)))
    tracked = Entity("tracked", tracked=True)
    sensor = Entity("sensor", frame_id="tool")
    transforms = (TransformSample("map", "tool", 0, Pose()),
                  TransformSample("map", "tool", 1000, Pose((4., 0., 0.))))
    scene = SpatialScene(clouds=(a, b, c), entities=(frame, solid, child, tracked, sensor),
                         transforms=transforms, meshes=(mesh,))
    v.set_scene(scene)
    v.set_camera(Camera(v.width(), v.height()).view(1))
    base, edit, local = v._draws
    fixed = v._parts[:2]
    assert v.set_frame(SpatialFrame(FrameMeta(), 10, 0, pose=Pose(), part_poses={"mount": Pose((7., 0., 0.))}))
    assert v._parts[1].transform[0, 3] == 7.
    update = replace(b, revision=1, origin=(4., 1., 0.))
    assert v.apply_delta(SceneDelta(0, 1, 500, clouds=(update,)))
    assert v._draws[0] is base and v._draws[1] is not edit and v._draws[2] is not local
    assert v._draws[1].world(0)[0] == 4. and v._draws[2].world(0)[0] == 3.
    for part, old in zip(v._parts[:2], fixed):
        assert part.transform is old.transform and part.bounds is old.bounds
        assert part.stamp_ns == 500 and part.transform[0, 3] == -2.
    assert v._parts[-1].entity is sensor and v._parts[-1].transform[0, 3] == 2.
    assert v.select_object("solid") and v.selection.stamp_ns == 500
    assert v.pick(*v.camera.project(a.origin)).stamp_ns == 500
    assert v.set_frame(SpatialFrame(FrameMeta(), 600, 1, pose=Pose((8., 0., 0.)), joint_values={"slide": 5.}))
    assert v._parts[2].transform[0, 3] == 3. and v._parts[3].transform[0, 3] == 8.
    swapped = replace(mesh, vertices=mesh.vertices*3.)
    assert v.apply_delta(SceneDelta(1, 2, 800, remove=("fixed",), meshes=(swapped,)))
    assert len(v._draws) == 2 and v._parts[1].mesh is swapped
    assert v._parts[1].transform is not fixed[1].transform
    assert v._parts[1].bounds[1][0] == 1.
    assert v.apply_delta(SceneDelta(2, 3, 1000, entities=(replace(frame, pose=Pose()), solid)))
    assert v._parts[1].transform[0, 3] == 0.
    before = v._draws
    assert not v.apply_delta(SceneDelta(3, 4, 1001))
    assert v._draws is before and v.scene.revision == 3
    v.reset_stream()
    assert not v._draws and not v._fixed_parts and not v._parts
    v.close()
    v.deleteLater()
    print("[通过] 固定几何复用、增量改动、关节与定位、时刻对齐、替换、失效和清理")


if __name__ == "__main__":
    main()
