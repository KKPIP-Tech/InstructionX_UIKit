# -*- coding: utf-8 -*-
"""同窗普通控件和原生视口的合成、缩放及切换，验证提交与真实像素。"""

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

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
from InstructionX_UIKit.spatial import Camera, CloudBlock, SpatialScene
from tests.perf.qt_workspace import dispose, passive


def main():
    app = QApplication.instance() or QApplication([])
    desktop = "--desktop" in sys.argv
    root = QWidget()
    passive(root)
    root.setWindowFlag(Qt.WindowStaysOnBottomHint)
    box = QVBoxLayout(root)
    v = SpatialView(root)
    text = QLabel("状态", root)
    box.addWidget(v)
    box.addWidget(text)
    v.set_scene(SpatialScene(clouds=(CloudBlock.from_xyz("p", [[0, 0, 1.]], rgb=[[237, 51, 73]]),)))
    v.set_config(color_mode="rgb", point_size=10)
    signals = []
    v.frame_submitted.connect(signals.append)
    root.resize(780, 520)
    root.show()
    QTest.qWait(150)
    if desktop:
        from tests.perf.spatial_capture import read_window_client
        assert v.backend == "rhi" and signals

    def check(offset):
        text.setText(f"修订 {offset}")
        cam = Camera(v.width(), v.height()).view(1).pan(offset, 20)
        v.set_camera(cam)
        QTest.qWait(80)
        if desktop:
            snap = v.diagnostics()["last_submission"]
            assert snap["camera_revision"] == v.diagnostics()["camera_revision"]
            assert snap["physical"] == (v.size()*v.devicePixelRatioF()).toTuple()
            image = read_window_client(root)
        else:
            image = root.grab().toImage()
        local = cam.project((0., 0., 1.))
        x, y = (round((p+q)*v.devicePixelRatioF()) for p, q in zip(local, v.pos().toTuple()))
        assert image.pixelColor(x, y).getRgb()[:3] == (237, 51, 73)
        if offset:
            assert image.pixelColor(x-round(offset*v.devicePixelRatioF()), y).getRgb()[:3] != (237, 51, 73)

    check(0)
    check(75)
    check(-62)
    root.resize(648, 440)
    QTest.qWait(60)
    check(45)
    root.hide()
    QTest.qWait(35)
    count = len(signals)
    for i in range(12):
        v.set_camera(v.camera.pan(i, 1.))
    QTest.qWait(55)
    assert len(signals) == count
    root.show()
    QTest.qWait(80)
    check(-84)
    v.rebuild_surface()
    QTest.qWait(120)
    check(68)
    assert not v.diagnostics()["failure"]
    dispose(root)
    print("[通过] 同窗状态与投影同步、跨尺寸更新、无残影、显隐和重建")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
