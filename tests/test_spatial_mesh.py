# -*- coding: utf-8 -*-
"""检查真实共享网格、深度遮挡、传感器和随动选择。"""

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
from InstructionX_UIKit.spatial import (
    CloudBlock, Entity, FrameMeta, MeshAsset, Pose, Sensor, SpatialFrame, SpatialScene,
)


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(800, 480)
    mesh = MeshAsset("mesh", [[-.5, -.5, 1], [.5, -.5, 1], [0, .5, 1]],
                     [[0, 1, 2]], colors=[[0., 1., 0.]]*3)
    view.set_scene(SpatialScene(meshes=[mesh], entities=[
        Entity("a", "mesh"), Entity("b", "mesh", pose=Pose((1.5, 0, 0))),
        Entity("missing", "none", pose=Pose((2, 0, 0)), sensor=Sensor(1., 2.))],
        clouds=[CloudBlock.from_xyz("points", [[0., 0., 0.]], rgb=[[255, 0, 0]])]))
    view.set_camera("top")
    view.set_config(color_mode="rgb", point_size=10)
    view.show()
    QTest.qWait(100)
    pos = view.camera.project((0, 0, 0))
    result = view.pick(*pos)
    assert result.snap == "triangle" and result.object_id == "a" and result.source_id == 0
    assert abs(result.point[2]-1.) < 1.e-7
    view._click(pos, False)
    img = view.grab().toImage()
    x, y = (int(v*img.devicePixelRatio()) for v in pos)
    pix = img.pixelColor(x, y)
    assert pix.green() > 90 and pix.red() < 5, pix
    d = view.diagnostics()
    assert d["missing_meshes"] == ("missing",)
    if "--desktop" in sys.argv:
        assert view.backend == "rhi" and d["mesh_assets"] == 1 and d["mesh_instances"] == 2, d
    view.set_depth_range((-1., .2))
    assert view.pick(*pos).snap == "point" and view.selection is None
    img = view.grab().toImage()
    assert img.pixelColor(x, y).red() == 255
    view.set_depth_range((1.1, 2.))
    assert view.pick(*pos) is None
    view.set_depth_range()
    assert not view.select_object("no-such-object")
    assert view.select_object("a") and view.selection.approximate
    assert view.selection.snap == "object"
    assert view.set_frame(SpatialFrame(FrameMeta(), 5, 0, part_poses={"a": Pose((.1, 0, 0))}))
    assert np.isclose(view.selection.point[0], .1)
    view._click(pos, False)
    assert view.set_frame(SpatialFrame(FrameMeta(), 10, 0, part_poses={"a": Pose((0, 0, -2))}))
    assert abs(view.selection.point[2]+1) < 1.e-7
    assert view.pick(*pos).snap == "point"
    img = view.grab().toImage()
    assert img.pixelColor(x, y).red() == 255
    if view.backend == "rhi":
        assert d["mesh_upload_bytes"] == view.diagnostics()["mesh_upload_bytes"]
    view.close()
    view.deleteLater()
    QTest.qWait(10)
    print("[通过] 实例复用、点云与三角面遮挡互换、选中点跟随和资源清理")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
