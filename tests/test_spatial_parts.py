# -*- coding: utf-8 -*-
"""单独发布部件世界位姿时，按真实定位来源更新、冻结、选取并恢复。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import numpy as np

from InstructionX_UIKit.components import SpatialView

from dataclasses import replace
from time import monotonic_ns

from InstructionX_UIKit.spatial import (
    Camera, Entity, FrameMeta, MeshAsset, Pose, RuntimePolicy, SpatialFrame, SpatialScene,
)


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(800, 480)
    view.show()
    view.set_config(read_only=False)
    view.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True, pose_age_ns=20))
    mesh = MeshAsset("mesh", [[-.5, -.5, 1], [.5, -.5, 1], [0., .5, 1]], [[0, 1, 2]])
    entities = (Entity("arm", tracked=True), Entity("tool", "mesh", parent="arm", pose=Pose((1., 0., 0.))),
                Entity("station"), Entity("other", tracked=True))
    scene = SpatialScene(meshes=(mesh,), entities=entities)
    view.set_scene(scene)
    assert view.set_follow_target("tool")
    view.set_camera("follow")
    frame = SpatialFrame(FrameMeta(), 10, 0, part_poses={"arm": Pose((2., 1., 0.)), "station": Pose((1., 1., 0.))})
    assert view.set_frame(frame, now_ns=11)
    assert not view._follow_warning and not view._status_key()
    assert view.pose is None and view.source_states()["pose"].quality == "missing"
    assert view.source_states()["parts"].age_ns == 1 and not view.trajectory()
    assert not view.authorize_intents("host", "arm", valid_until_ns=monotonic_ns()+10**9, timeout_ns=10**8)
    assert np.allclose(view.camera.center, (3., 1., .54)) and view.select_object("tool")
    assert view.selection.stamp_ns == 10 and view.select_object("station")
    assert np.allclose(view.selection.point, (1., 1., 0.))
    assert view.set_frame(replace(frame, stamp_ns=22, part_poses={"arm": Pose((5., 0., 1.))}), now_ns=23)
    assert np.allclose(view.camera.center, (6., 0., 1.54))
    assert view.select_object("tool")
    view.refresh_sources(50)
    frozen = view.camera
    assert view._follow_warning and view.source_states()["parts"].quality == "stale"
    assert view.set_frame(replace(frame, stamp_ns=25), now_ns=55)
    assert view.selection.stamp_ns == 22 and view.camera == frozen
    view.set_camera(Camera(view.width(), view.height()).view(1))
    hit = view.pick(*view.camera.project((6., 0., 2.)))
    assert hit.object_id == "tool" and hit.stamp_ns == 22 and hit.snap == "triangle"
    view.set_camera("follow")
    assert view.set_frame(replace(frame, stamp_ns=80, pose=Pose((6., 0., 0.)), pose_stamp_ns=50), now_ns=81)
    assert view.source_states()["pose"].quality == "stale"
    assert view.pose is None and not view._follow_warning
    assert np.allclose(view.camera.center, (3., 1., .54))
    assert view.set_frame(SpatialFrame(FrameMeta(), 95, 0, pose=Pose((1., 0., 2.)), pose_stamp_ns=90), now_ns=96)
    assert view.selection.stamp_ns == 90 and np.allclose(view.camera.center, (2., 0., 2.54))
    assert view.set_frame(replace(frame, stamp_ns=105, part_poses={"tool": Pose((3., 2., 1.))}), now_ns=108)
    assert view.selection.stamp_ns == 105 and np.allclose(view.camera.center, (3., 2., 1.54))
    assert not view._follow_warning and view.set_follow_target("other") and view._follow_warning
    assert view.select_object("other") and view.selection.stamp_ns == 90
    assert view.set_follow_target("tool") and not view._follow_warning
    last = view.camera
    assert view.set_frame(replace(frame, stamp_ns=110, part_poses={"station": Pose((1., 1., 1.))}), now_ns=114)
    assert view._follow_warning and view.camera == last
    assert view.set_frame(replace(frame, stamp_ns=122), now_ns=125)
    assert not view._follow_warning
    view.close()
    view.deleteLater()
    QTest.qWait(10)
    print("[通过] 整机与独立分支位姿、过期冻结、世界坐标继承、跟随与拾取时刻")


if __name__ == "__main__":
    main()
