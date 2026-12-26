# -*- coding: utf-8 -*-
"""独立重投影的像素抽样对照。核对方向、协方差、排序和采样边界。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, GaussianBlock, SpatialScene
from InstructionX_UIKit.spatial.render import snapshot, software_image
from tests.perf.spatial_quality import difference, reference, sample_grid


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView(backend="raster")
    view.resize(549, 287)
    view.show()
    app.processEvents()
    rng = np.random.default_rng(32)
    n = 786
    rotation = rng.normal(size=(n, 4))
    def make(key):
        return GaussianBlock(key, rng.normal(size=(n, 3)), rng.uniform(.002, .15, (n, 3)),
                             rotation, rng.uniform(.07, .85, n), rng.normal(0, .4, (n, 16, 3)))
    view.set_scene(SpatialScene(gaussians=(make("b"), make("a"))))
    view.set_camera(replace(Camera(view.width(), view.height()), span=(5., 3.), target=(0., 0., 0.)))
    frame = snapshot(view)
    size = view.size().toTuple()
    xy = sample_grid(size)
    assert np.array_equal(xy, sample_grid(size))
    assert np.all((xy >= 0) & (xy < size))
    stats = {}
    image = software_image(frame, size, stats)
    assert image.format() == QImage.Format_RGBA8888
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(size[1], size[0], 4)
    fixed = pixels[xy[:, 1], xy[:, 0], :3]
    rgb, count, verify = reference(frame, size, xy, ink("instrument.scope").getRgb()[:3])
    assert all(verify[k] == stats[k] for k in ("V", "K", "longest"))
    assert np.count_nonzero(count) > len(xy)*.5
    assert difference(fixed, rgb, count > 0)["pixels_ok"]
    assert not difference(fixed, 255-rgb, count > 0)["pixels_ok"]
    with np.testing.assert_raises(ValueError):
        reference(frame, size, np.array([[0, 0], [1, 1]]), (0, 0, 0))
    view.close()
    view.deleteLater()
    print("[通过] 分区计数、双精度投影、透明叠加、可见区误差与偏差检测")


if __name__ == "__main__":
    main()
