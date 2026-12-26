# -*- coding: utf-8 -*-
"""地图连续修订时允许完成测量。只有相同几何可继承端点，避免保留已移动的三角面。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import (
    Camera, CloudBlock, Entity, FrameMeta, MeshAsset, Pose, RuntimePolicy, SceneDelta, SpatialFrame, SpatialScene,
)


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView(backend="raster")
    view.resize(840, 480)
    view.show()
    app.processEvents()
    view.set_camera(Camera(840, 480).view(1))
    a = CloudBlock.from_xyz("fixed", [[-3., 0., 0.], [0., 0., 4.]], source_ids=[800, 910])
    block = CloudBlock.from_xyz("other", [[0., 1., 1.]])
    mesh = MeshAsset("asset", [[-.5, -.5, 1.], [.5, -.5, 1.], [0., .5, 1.]], [[0, 1, 2]])
    unit = Entity("tool", "asset", pose=Pose((2., 0., 0.)))
    view.set_scene(SpatialScene(clouds=(a, block), meshes=(mesh,), entities=(unit,)))
    results, revisions = [], []
    view.measurement_finished.connect(results.append)
    view.scene_changed.connect(lambda n: revisions.append((n, view.measurement)))
    view.set_tool("measure")
    left, right, body = (view.camera.project(p) for p in ((-3., 0., 0.), (0., 0., 4.), (2., 0., 1.)))
    view._click(left, False)
    for i in range(1, 11):
        changed = replace(block, origin=(i*.25, 1., 0.), revision=i)
        assert view.apply_delta(SceneDelta(i-1, i, 10*i, clouds=(changed,)))
        assert view._anchor and view._anchor.revision == i and view._anchor.source_id == 800
    view._click(right, False)
    old, = results
    assert old.distance == 5 and old.start.stamp_ns == old.end.stamp_ns == 100
    assert view.apply_delta(SceneDelta(10, 11, 110, remove=("other",)))
    current = view.measurement
    assert current.distance == old.distance and current.start.revision == current.end.revision == 11
    assert current.start.stamp_ns == current.end.stamp_ns == 110 and old.start.stamp_ns == 100
    assert current.end.source_id == 910 and len(results) == 1
    assert view.apply_delta(SceneDelta(11, 12, 120, clouds=(replace(a, revision=1),)))
    assert view.measurement is None and revisions[-1] == (12, None)
    view._click(body, False)
    assert view._anchor.snap == "triangle"
    assert view.apply_delta(SceneDelta(12, 13, 130))
    view._click(left, False)
    assert view.measurement.start.stamp_ns == 130
    assert view.set_frame(SpatialFrame(FrameMeta(), 140, 13, pose=Pose()))
    assert view.measurement and view.measurement.start.snap == "triangle"
    assert view.set_frame(SpatialFrame(FrameMeta(), 150, 13, part_poses={"tool": Pose((2., 1., 0.))}))
    assert not view.measurement
    assert view.set_frame(SpatialFrame(FrameMeta(), 160, 13, pose=Pose()))
    view._click(body, False)
    assert view._anchor
    assert view.apply_delta(SceneDelta(13, 14, 170, meshes=(replace(mesh, revision=1),)))
    assert not view._anchor
    view.set_tool("ground")
    view._click(left, False)
    assert view.apply_delta(SceneDelta(14, 15, 180))
    view._click(right, False)
    assert view.measurement.distance == 3.
    assert view.apply_delta(SceneDelta(15, 16, 190, loop_closure=True))
    assert not view.measurement and revisions[-1] == (16, None)
    view._click(left, False)
    view.set_runtime_policy(RuntimePolicy(mode="playback"))
    assert not view._anchor
    view._click(left, False)
    assert not view.apply_delta(SceneDelta(10, 11, 200))
    assert not view._anchor and not view.measurement
    view.close()
    view.deleteLater()
    print("[通过] 增量之间完成测量、原始点身份、三角面移动、网格替换、回环和模式切换")


if __name__ == "__main__":
    main()
