# -*- coding: utf-8 -*-
"""覆盖动态扫描选点和测距的时间域、过期条件与同场景重发。"""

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
    Camera, CloudBlock, Entity, FrameMeta, Measurement, Pose, RuntimePolicy, SpatialFrame, SpatialScene,
)


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    v.resize(400, 300)
    v.show()
    v.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True, scan_age_ns=50))
    raw = CloudBlock.from_xyz("static", [[2., 0., 0.]])
    scene = SpatialScene(stamp_ns=5, revision=4, entities=[Entity("unit", tracked=True)], clock_id="sim",
                         clouds=[raw])
    v.set_scene(scene)
    v.set_camera(Camera(400, 300).view(1))
    source = CloudBlock.from_xyz("raw", [[0., 0., 1.]], layer="lidar")
    frame = SpatialFrame(FrameMeta(), 24, 4, clock_id="sim", pose=Pose((1, 2, 0)),
                         scans=(source,), scan_stamp_ns=18)
    assert v.set_frame(frame, now_ns=24)
    at = v.camera.project((0., 0., 1.))
    other = v.camera.project((2., 0., 0.))
    v._click(at, False)
    picked = v.selection
    assert picked and picked.stamp_ns == 18 and picked.clock_id == "sim" and picked.dynamic
    assert v.pick(*other).stamp_ns == 5
    with np.testing.assert_raises(ValueError):
        Measurement(picked, replace(picked, clock_id="monotonic"))
    v.set_scene(replace(scene))
    assert v.selection and v._parts and v.frame is frame
    v.set_tool("measure")
    v._click(at, False)
    v._click(other, False)
    assert v.measurement
    v.set_layer_visible("scan", False)
    assert not v.selection and not v.measurement and not v.pick(*at)
    v.set_layer_visible("scan", True)
    v.set_tool("select")
    v._click(at, False)
    assert v.set_frame(replace(frame, stamp_ns=25), now_ns=25) and v.selection
    assert v.set_frame(replace(frame, stamp_ns=26, scan_stamp_ns=19), now_ns=26)
    assert not v.selection
    v._click(at, False)
    assert v.selection
    v.refresh_sources(80)
    assert not v.selection and not v.pick(*at)
    assert v.select_object("unit")
    v.set_scene(v.scene)
    assert v.selection and v._parts and np.allclose(v._parts[0].transform[:3, 3], (1., 2., 0.))
    v.set_scene(replace(scene, entities=[]))
    assert not v.selection and not v._parts and not v.frame
    v.set_depth_range((2., 3.))
    v.set_tool("ground")
    v._click(other, False)
    assert v._hint == "clipped" and not v._anchor
    v.close()
    v.deleteLater()
    QTest.qWait(5)
    print("[通过] 时钟、来源样点、动态测量、图层隐藏、过期、剖面与同场景姿态")


if __name__ == "__main__":
    main()
