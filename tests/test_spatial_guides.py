# -*- coding: utf-8 -*-
"""地面与点云分层、相机正交方片和真实倍率。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import numpy as np

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, CloudBlock, FrameMeta, Route, SpatialFrame, SpatialScene, upright
from InstructionX_UIKit.spatial.guides import grid, nice_step
from InstructionX_UIKit.spatial.device import shader


def main():
    app = QApplication.instance() or QApplication([])
    assert 40 <= nice_step(40, 55)*55 <= 100
    assert grid(Camera(420, 300, basis=upright(.1, 0.)), 0.) is None
    for angle in (.026, .17, 1.5, 2.2):
        c = Camera(1024, 740, basis=upright(.86, angle)).pan(1.e5, -1.e4)
        lines = grid(c, 0.)
        assert np.isfinite(lines).all() and 0 < len(lines) < 1024
    assert shader("grid.vert").isValid() and shader("grid.frag").isValid()
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(610, 420)
    view.set_scene(SpatialScene(clouds=(CloudBlock.from_xyz("a", [[0, 0, 0]]),)))
    view.show()
    app.processEvents()
    blank = view.grab().toImage()
    for key in ("ground", "axes", "legend", "scale"):
        view.set_layer_visible(key, True)
        assert view.grab().toImage() != blank
        view.set_layer_visible(key, False)
        assert view.grab().toImage() == blank
    view.set_scene(SpatialScene())
    view.set_camera(Camera(view.width(), view.height()).view(1))
    points = np.column_stack((np.linspace(-7, 7, 4096), np.zeros((4096, 2))))

    def trace(stamp, name):
        frame = SpatialFrame(FrameMeta(), stamp, 0, routes=(Route("path", points, name),))
        assert view.set_frame(frame)
        QTest.qWait(40)
        image = view.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
        a = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
        stripe = a[image.height()//2-2:image.height()//2+2, :, :3].astype(int)
        return (np.abs(stripe-stripe[:, :1]).max(axis=(0, 2)) > 12).astype(int)

    solid = trace(1, "actual")
    dashed = trace(2, "planned")
    assert np.sum(np.diff(solid) > 0) == 1
    assert np.sum(np.diff(dashed) > 0) >= 5 and 0 < dashed.sum() < solid.sum()
    if "--desktop" in sys.argv:
        assert view.backend == "rhi"
    view.deleteLater()
    QTest.qWait(20)
    print("[通过] 相机方向、地面、标尺与图例独立可见")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
