# -*- coding: utf-8 -*-
"""测试跟随部件原点、冻结、目标变化、模式切换及会话清理。"""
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
from InstructionX_UIKit.spatial import Entity, FrameMeta, Joint, Pose, RuntimePolicy, SpatialFrame, SpatialScene


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    v.resize(640, 480)
    v.setAttribute(Qt.WA_ShowWithoutActivating)
    v.show()
    v.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True, pose_age_ns=80))
    carrier = Entity("carrier", tracked=True)
    fork = Entity("fork", parent="carrier", pose=Pose((1., 0., 1.)), joint=Joint("prismatic", (0., 0., 1.)))
    station = Entity("station", pose=Pose((20., 0., 2.)))
    meta = FrameMeta(source="local", session="first")
    scene = SpatialScene(meta, entities=(fork, carrier, station))
    v.set_scene(scene)
    assert v.set_follow_target("fork") and v.camera.camera == 0
    v.set_camera("follow")
    assert v.follow_target == "fork" and v._follow_warning
    assert not v.set_follow_target("unknown") and v.follow_target == "fork"
    frame = SpatialFrame(meta, 10, 0, pose=Pose((2., 0., 0.)), joint_values={"fork": 2.})
    assert v.set_frame(frame, now_ns=10)
    assert np.allclose(v.camera.center, (3., 0., 3.54)) and not v._follow_warning
    v.set_camera(v.camera.pan(32, -5))
    before = v.camera.center
    v.refresh_sources(100)
    assert v._follow_warning and v.camera.center == before
    assert v.set_frame(replace(frame, stamp_ns=101, joint_values={"fork": 3.}), now_ns=110)
    assert not v._follow_warning and np.allclose(v.camera.center, np.add(before, (0., 0., 1.)))
    saved = v.camera
    v.set_scene(replace(scene, revision=1, entities=(carrier, station)))
    assert v._follow_warning and v.camera == saved and v.follow_target == "fork"
    assert v.set_frame(SpatialFrame(meta, 111, 1, pose=Pose((14., 5., 3.))), now_ns=111)
    assert v.camera == saved
    v.set_scene(replace(scene, revision=2))
    assert v.set_frame(replace(frame, stamp_ns=124, revision=2), now_ns=125)
    assert np.allclose(v.camera.center, before)
    assert v.set_follow_target("station") and not v._follow_warning
    assert np.allclose(v.camera.center, np.add(v.camera.target, (20., 0., 2.)))
    assert v.set_follow_target() and v.follow_target is None
    assert np.allclose(v.camera.center, np.add(v.camera.target, (2., 0., 0.)))
    v.set_camera("top")
    assert v.set_follow_target("fork")
    QTest.keyClick(v, Qt.Key_F)
    assert np.allclose(v.camera.center, (3., 0., 3.54))
    v.activate_session("local", "next", epoch=1)
    assert v.follow_target is None and v._follow_warning
    v.close()
    v.deleteLater()
    QTest.qWait(5)
    print("[通过] 部件原点、关节运动、跟随偏移、断流、整机切换和新会话清理")


if __name__ == "__main__":
    main()
