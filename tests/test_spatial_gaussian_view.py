# -*- coding: utf-8 -*-
"""混合场景、不可量测的高斯外观和可版本化分块。"""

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

from InstructionX_UIKit.spatial import (BlockInfo, Camera, CloudBlock, GaussianPolicy, SceneDelta,
                                        SceneIndex, SpatialScene)
from test_spatial_splat import atom


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView(backend="raster")
    v.resize(201, 181)
    v.show()
    v.set_camera(replace(Camera(201, 181).view(1), target=(0., 0., 0.), span=(2., 2.)))
    red = atom("red", -.3, [1., 0., 0.])
    green = atom("green", .3, [0., 1., 0.])
    scene = SpatialScene(gaussians=(green, red))
    v.set_scene(scene)
    v.grab()
    info = v.diagnostics()["gaussians"]
    assert info["V"] == info["N"] == info["R"] == 2 and info["contributions"] > 0
    middle = (100.5, 90.5)
    assert v.pick(*middle) is None
    v.set_tool("measure")
    v._click(middle, False)
    assert not v._anchor
    cloud = CloudBlock.from_xyz("center", [[0, 0, 0]], rgb=np.array([[0, 0, 255]], np.uint8))
    v.set_config(color_mode="rgb", point_size=7)
    v.set_scene(replace(scene, clouds=(cloud,)))
    pix = v.grab().toImage()
    c = pix.pixelColor(pix.width()//2, pix.height()//2)
    assert c.red() == 0 and abs(c.green()-128) < 3 and abs(c.blue()-128) < 3, c
    assert v.pick(*middle).object_id == "center"
    v.set_layer_visible("gaussian", False)
    v.grab()
    assert not v.diagnostics()["gaussians"].get("V")
    v.set_layer_visible("gaussian", True)
    v.set_gaussian_policy(GaussianPolicy(record_limit=1))
    v.grab()
    assert v.diagnostics()["gaussians"]["overflow"]
    assert v.apply_delta(SceneDelta(0, 1, 1, gaussians=(), remove=("center",)))
    v.set_gaussian_policy(GaussianPolicy())
    pending = []
    v.blocks_requested.connect(pending.extend)
    v.set_scene_index(SceneIndex((BlockInfo(green.block_id, green.bounds, 1, kind="gaussian"),)))
    assert v.submit_gaussian_blocks(((pending[-1], green),)) == 1
    app.processEvents()
    v.grab()
    info = v.diagnostics()["gaussians"]
    assert info["V"] == info["N"] == info["R"] == 1
    assert v.pick(*middle) is None
    assert v.fit_scene()
    v.close()
    v.deleteLater()
    QTest.qWait(10)
    print("[通过] 场景快照、透明和不透明混合、超限、不可精确量测和分块高斯")


if __name__ == "__main__":
    main()
