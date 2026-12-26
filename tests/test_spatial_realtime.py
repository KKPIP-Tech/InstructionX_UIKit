# -*- coding: utf-8 -*-
"""验证断流、摄像机独立性、回环和可靠事件分流。"""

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
from InstructionX_UIKit.spatial import (
    SpatialScene, SpatialFrame, RuntimePolicy, FrameMeta, Route, CloudBlock,
    Pose, SceneDelta, SpatialEvent, TransformSample,
)


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.resize(600, 400)
    view.show()
    view.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True,
                                         pose_age_ns=80, scan_age_ns=200, history=3))
    meta = FrameMeta(source="a", session="b")
    view.set_scene(SpatialScene(meta, revision=1))
    view.set_camera("follow")
    track = Route("plan", [[0, 0, 0], [0, 0, 2]], "planned", [0, 40])
    block = CloudBlock.from_xyz("s", [[1, 3, 4]], frame_id="lidar", layer="scan")
    tf = TransformSample("map", "lidar", 0, Pose((2, 3, 4)), True)
    frame = SpatialFrame(meta, 20, 1, pose=Pose((3, 4, 1)), scans=(block,),
                         routes=(track,), transforms=(tf,))
    changed = []
    view.source_state_changed.connect(changed.append)
    assert view.set_frame(frame, now_ns=20)
    assert view.camera.center == (3., 4., 1.54)
    assert view.path_deviation() == 5
    assert np.allclose(view._draw_clouds()[0].world(0), [3, 6, 8])
    assert not view.set_frame(replace(frame, stamp_ns=21, transforms=()), now_ns=22)
    assert view.frame is frame
    view.refresh_sources(110)
    assert not view.source_states()["pose"].current and view.path_deviation() is None
    assert len(view._draw_clouds()) == 1
    view.refresh_sources(230)
    assert not view._draw_clouds() and view.pose is frame.pose
    assert any(s.quality == "stale" for s in changed)
    view.set_camera(view.camera.orbit(55, 30))
    view.grab()
    assert view.set_frame(replace(frame, stamp_ns=30, pose=Pose()), now_ns=310)
    assert view.pose is frame.pose and view.frame.pose != view.pose
    assert view.set_frame(replace(frame, stamp_ns=320), now_ns=330)
    assert view.trajectory()[-1][0] > view.trajectory()[0][0]
    assert view.apply_delta(SceneDelta(1, 2, 350, meta, loop_closure=True))
    assert not view.set_frame(frame)
    frame = replace(frame, stamp_ns=360, revision=2)
    assert view.set_frame(frame, now_ns=370)
    assert view.trajectory()[-1][0] > view.trajectory()[-2][0]
    inbox = view.open_inbox(capacity=2)
    assert inbox.publish(replace(frame, stamp_ns=400))
    events = []
    view.event_received.connect(events.append)
    assert inbox.publish(SpatialEvent("a", "b", 0, 1, "alert"))
    view.drain_inbox()
    assert len(events) == 1 and view.frame.stamp_ns == 400
    conflicts = []
    view.resync_requested.connect(conflicts.append)
    view.refresh_sources(19)
    assert conflicts == ["clock"] and view.diagnostics()["resync"]
    view.activate_session("a", "b", epoch=1)
    assert inbox.status()["closed"] and view.frame is None
    view.set_scene(SpatialScene(meta, epoch=1))
    assert not view.set_frame(frame)
    view.hide()
    assert not view._timer.isActive()
    view.deleteLater()
    QTest.qWait(20)
    print("[通过] 跟随、时效、断流冻结、轨迹分段、时钟与会话切换")


if __name__ == "__main__":
    main()
