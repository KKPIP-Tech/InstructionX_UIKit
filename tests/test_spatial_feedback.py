# -*- coding: utf-8 -*-
"""核对 Qt 无障碍接口、语义变化、故障与宿主语言优先级。"""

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
from PySide6.QtGui import QAccessible

from InstructionX_UIKit.i18n import set_language
from InstructionX_UIKit.spatial import Camera, CloudBlock, FrameMeta, Pose, RuntimePolicy, SceneDelta, SpatialFrame, SpatialScene


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.resize(360, 160)
    view.show()
    set_language("en", root=view)
    interface = QAccessible.queryAccessibleInterface(view)
    desc = lambda: interface.text(QAccessible.Text.Description)
    assert interface.text(QAccessible.Text.Name) == "Spatial view" and "No spatial data" in desc()
    meta = FrameMeta(source="bridge", session="a")
    single = CloudBlock.from_xyz("one", [[0, 0, 1]])
    view.set_scene(SpatialScene(meta, revision=1, clouds=(single,)))
    assert "Points 1 · Objects 0 · Gaussians 0 · Indexed elements 0" in desc()
    points = CloudBlock.from_xyz("block13", [[0, 0, 1], [3, 4, 13]])
    view.set_scene(SpatialScene(meta, revision=2, clouds=(points,)))
    home = Camera(360, 160).view(1)
    view.set_camera(home)
    view._click(home.project((0., 0., 1.)), False)
    assert "Points 2" in desc() and "Selected block13" in desc()
    view.set_tool("measure")
    for pt in points.world_xyz():
        view._click(view.camera.project(pt), False)
    assert "13.000" in desc() and "5.000" in desc() and "+12.000" in desc()
    view.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True, pose_age_ns=30))
    frame = SpatialFrame(meta, 100, 2, pose=Pose((2., 1., 1.)))
    view.set_camera("follow")
    assert "Tracking lost" in desc()
    assert view.set_frame(frame, now_ns=105)
    spoken = desc()
    assert "Tracking lost" not in spoken
    for n in range(1, 41):
        now = 100+n
        assert view.set_frame(replace(frame, stamp_ns=now, pose=Pose((n*.1, 1., 1.))), now_ns=now+5)
        assert desc() == spoken
    center = view.camera.center
    view.refresh_sources(230)
    assert "Stale" in desc() and "Tracking lost" in desc() and center == view.camera.center
    assert view.set_frame(replace(frame, stamp_ns=250, meta=replace(meta, quality="suspect", reason="weak")),
                          now_ns=255)
    assert "Suspect" in desc() and "weak" in desc()
    assert not view.set_frame(replace(frame, stamp_ns=300, pose_frame="lost"), now_ns=300)
    assert "missing_transform" in desc() and view.diagnostics()["rejection"]
    assert view.set_frame(replace(frame, stamp_ns=301), now_ns=301)
    assert "missing_transform" not in desc()
    assert view.apply_delta(SceneDelta(2, 3, 320, meta, loop_closure=True))
    assert "Loop closure" in desc()
    assert not view.apply_delta(SceneDelta(2, 4, 330, meta))
    assert "base_revision" in desc() and view.diagnostics()["resync"]
    assert not view.grab().isNull()
    view.reset_stream()
    view.set_texts({"name": "Deck", "help": "Test controls", "empty": "Awaiting bridge"})
    set_language("zh_CN", root=view)
    assert view.accessibleName() == "Deck" and "Test controls" in desc() and "Awaiting bridge" in desc()
    view.setAccessibleDescription("Host")
    view.set_texts({})
    set_language("en", root=view)
    assert view.accessibleName() == "Spatial view" and desc() == "Host"
    view.close()
    view.deleteLater()
    QTest.qWait(5)
    print("[通过] 读屏摘要、测距、跟随冻结、变换拒收、回环、重同步与双语覆盖")


if __name__ == "__main__":
    main()
