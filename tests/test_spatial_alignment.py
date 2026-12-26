# -*- coding: utf-8 -*-
"""时钟推进或坐标链校正导致地图和扫描移动后，旧世界坐标不可继续作为端点。"""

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
    Camera, CloudBlock, Entity, FrameMeta, Pose, SceneDelta, SpatialFrame, SpatialScene, TransformSample,
)


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView(backend="raster")
    v.resize(525, 310)
    v.show()
    app.processEvents()
    v.set_camera(Camera(v.width(), v.height()).view(1))
    local = CloudBlock.from_xyz("block", [[1., 0., 0.]], frame_id="sensor")
    direct = CloudBlock.from_xyz("map", [[-2., 0., 0.]])
    edges = (TransformSample("map", "sensor", 0, Pose()),
             TransformSample("map", "sensor", 100, Pose((3., 0., 0.))))
    origin = v.camera.project((1., 0., 0.))
    here = v.camera.project((2.5, 0., 0.))
    there = v.camera.project((3.5, 0., 0.))
    static = v.camera.project((-2., 0., 0.))
    v.set_scene(SpatialScene(clouds=(local, direct), transforms=edges))
    events = []
    v.selection_changed.connect(events.append)
    v._click(origin, False)
    assert v.selection.point == (1., 0., 0.)
    assert v.apply_delta(SceneDelta(0, 1, 50))
    assert not v.selection and events[-1] is None and v.pick(*here).point == (2.5, 0., 0.)
    v._click(static, False)
    assert v.apply_delta(SceneDelta(1, 2, 75, transforms=edges))
    assert v.selection == v.pick(*static) and v.selection.stamp_ns == 75
    v.reset_stream()
    scene = SpatialScene(transforms=edges, entities=(Entity("tool", frame_id="sensor"),))
    v.set_scene(scene)
    assert v.select_object("tool") and v.selection.stamp_ns == 0
    v.set_scene(replace(scene, stamp_ns=50))
    assert v.selection.point == (1.5, 0., 0.) and events[-1].stamp_ns == 50
    v.reset_stream()
    v.set_scene(SpatialScene(clouds=(direct,)))
    frame = SpatialFrame(FrameMeta(), 100, 0, scans=(local,), scan_stamp_ns=50, transforms=edges)
    assert v.set_frame(frame, now_ns=100)
    v._click(here, False)
    assert v.selection.dynamic and v.selection.stamp_ns == 50
    v.set_tool("measure")
    v._click(here, False)
    v._click(static, False)
    assert v.measurement.distance == 4.5
    unrelated = (*edges, TransformSample("map", "other", 0, Pose(), True))
    assert v.set_frame(replace(frame, stamp_ns=101, transforms=unrelated), now_ns=101)
    assert v.selection and v.measurement
    corrected = (edges[0], replace(edges[1], pose=Pose((5., 0., 0.))))
    assert v.set_frame(replace(frame, stamp_ns=102, transforms=corrected), now_ns=102)
    assert not v.measurement and not v.selection and events[-1] is None
    assert not v.pick(*here) and v.pick(*there).point == (3.5, 0., 0.)
    v._click(there, False)
    assert v._anchor
    assert v.set_frame(replace(frame, stamp_ns=103), now_ns=103)
    assert not v._anchor and not v.measurement
    v.close()
    v.deleteLater()
    print("[通过] 时间插值、地图修订、静止选点、部件选择、相同采样时刻的变换修正与测量失效")


if __name__ == "__main__":
    main()
