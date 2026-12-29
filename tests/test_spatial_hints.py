# -*- coding: utf-8 -*-
"""场景切换和命中上下文变化后，不留失效的拾取或目标提示。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from time import monotonic_ns

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import (
    Camera, CloudBlock, FrameMeta, Pose, RuntimePolicy, SceneDelta, SpatialFrame, SpatialScene, upright,
)
from tests.perf.qt_workspace import dispose, passive


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    passive(view)
    view.setWindowFlag(Qt.WindowStaysOnBottomHint)
    view.resize(320, 180)
    view.set_texts(dict(precise="拾取原始点", clipped="已经裁剪", parallel="视线平行"))
    view.show()
    QTest.qWait(60)
    scene = SpatialScene(revision=1)
    view.set_scene(scene)
    cam = Camera(view.width(), view.height()).view(1)
    view.set_camera(cam)
    view.set_tool("measure")
    middle = (160., 90.)

    def check(key=""):
        assert view._hint == key
        for message in ("precise", "clipped", "parallel"):
            assert (view._text(message) in view.accessibleDescription()) == (message == key)

    try:
        view._click(middle, False)
        check("precise")
        view.set_scene(scene)
        check("precise")
        with np.testing.assert_raises(ValueError):
            view.set_scene(SpatialScene(revision=0))
        check("precise")
        assert view.apply_delta(SceneDelta(1, 2, 1))
        check("precise")
        raw = CloudBlock.from_xyz("target", [[0., 0., 0.]], rgb=[[29, 41, 89]])
        view.set_scene(replace(view.scene, clouds=(raw,)))
        check()
        view._click(middle, False)
        assert view._anchor.source_id == 0
        view._click((20., 35.), False)
        check("precise")
        assert view.apply_delta(SceneDelta(2, 3, 2, loop_closure=True))
        check()
        assert view._anchor is None
        view._click((10., 110.), False)
        check("precise")
        view.set_layer_visible("axes", True)
        check("precise")
        view.set_layer_visible("cloud", False)
        check()
        view._click(middle, False)
        check("precise")
        view._click(middle, True)
        check()
        view.set_tool("ground")
        view.set_depth_range((5., 6.))
        view._click(middle, False)
        check("clipped")
        view.set_depth_range()
        check()
        flat = replace(cam, basis=upright(0., 0.))
        view.set_camera(flat)
        view._click(middle, False)
        check("parallel")
        view.set_camera(flat.pan(40., 3.))
        check("parallel")
        view.set_camera(cam)
        check()
        view.set_runtime_policy(RuntimePolicy(mode="simulation"))
        view.set_config(read_only=False)
        assert view.set_frame(SpatialFrame(FrameMeta(), 100, 3, pose=Pose()))
        assert view.authorize_intents("simulation", "unit", valid_until_ns=monotonic_ns()+30_000_000_000,
                                      timeout_ns=1_000_000_000)
        assert view.set_tool("target")
        view.set_camera(flat)
        view._click(middle, False)
        check("parallel")
        assert not view.draft and not view.pending_intent
        view.set_camera(cam)
        check()
        view._click(middle, False)
        assert view.draft and not view.pending_intent
        view.set_camera(flat)
        QTest.mousePress(view, Qt.LeftButton, pos=view.rect().center())
        QTest.mouseRelease(view, Qt.LeftButton, pos=view.rect().center()*1.3)
        check("parallel")
        view.set_tool("select")
        check()
        assert not view.pending_intent
        if "--desktop" in sys.argv:
            assert view.backend == "rhi" and not view.diagnostics()["failure"]
    finally:
        dispose(view)
    print("[通过] 临时提示与读屏同步、增量保持、整图重置和几何条件恢复")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
