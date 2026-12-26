# -*- coding: utf-8 -*-
"""实际像素命中优先，跨轮廓吸附不穿透，重合点保留稳定源编号。"""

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

from InstructionX_UIKit.spatial import Camera, CloudBlock, Entity, MeshAsset, SpatialScene


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    v.resize(800, 500)
    v.show()
    QTest.qWait(15)
    v.set_config(point_size=2)
    v.set_camera(Camera(800, 500).view(1))
    dx = 3. / v.camera.scale
    tri = MeshAsset("tri", [[-.6, -.6, 1], [.6, -.6, 1], [0, .6, 1]], [[0, 1, 2]])
    origin = v.camera.project((0., 0., 0.))

    def load(x, z):
        v.set_scene(SpatialScene(meshes=[tri], entities=[Entity("link", "tri")],
                                 clouds=[CloudBlock.from_xyz("pts", [[x, 0., z]])]))

    load(dx, 2.)
    assert v.pick(*origin).snap == "triangle"
    assert v.pick(*v.camera.project((dx, 0., 2.))).snap == "point"
    load(0., 0.)
    assert v.pick(*origin).snap == "triangle"
    load(.3-dx*.4, 0.)
    outside = v.camera.project((.3+dx*.6, 0., 0.))
    assert v.pick(*outside) is None
    v.set_layer_visible("cloud", False)
    assert v.pick(*outside) is None
    v.set_layer_visible("cloud", True)
    load(.3-dx*.4, 2.)
    assert v.pick(*outside).snap == "point"
    assert v.pick(*outside, radius=0.) is None
    for count in (2, 65537):
        xyz = np.empty((count, 3))
        xyz[:] = (3., 0., 1.)
        xyz[[0, -1]] = (0., 0., 1.)
        ids = np.arange(count)[::-1]
        v.set_scene(SpatialScene(clouds=(CloudBlock.from_xyz("pts", xyz, source_ids=ids),)))
        assert v.pick(*origin).source_id == 0
    v.close()
    v.deleteLater()
    QTest.qWait(5)
    print("[通过] 不穿透表面吸附、轮廓遮挡、多倍率与分段稳定源索引")


if __name__ == "__main__":
    main()
