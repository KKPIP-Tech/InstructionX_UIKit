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
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import numpy as np

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, CloudBlock, SpatialScene, upright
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
    view.deleteLater()
    QTest.qWait(20)
    print("[通过] 相机方向、地面、标尺与图例独立可见")


if __name__ == "__main__":
    main()
