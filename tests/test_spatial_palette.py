# -*- coding: utf-8 -*-
"""物理像素对照，检查色标端点、旧三色、强度量程与亮暗主题。"""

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

from PySide6.QtGui import QColor

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.spatial import Camera, CloudBlock, SpatialScene
from InstructionX_UIKit.spatial.render import palette


def main():
    app = QApplication.instance() or QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    v = SpatialView()
    v.setAttribute(Qt.WA_ShowWithoutActivating)
    v.resize(800, 500)
    v.show()
    points = [(k, 0., k) for k in (-4., -2., 0., 2., 4.)]
    v.set_config(point_size=12, intensity_range=(100, 200), color_mode="intensity")
    v.set_scene(SpatialScene(clouds=(CloudBlock.from_xyz("a", points, intensity=[-1, 125, 150, 175, 205]),)))
    v.set_camera(Camera(800, 500).view(1))

    def samples(colors):
        QTest.qWait(45)
        pic = v.grab().toImage()
        for pt, expected in zip(points, colors, strict=True):
            x, y = v.camera.project(pt)
            c = pic.pixelColor(int(x*pic.devicePixelRatio()), int(y*pic.devicePixelRatio()))
            assert np.max(np.abs(np.subtract(c.getRgb(), QColor(expected).getRgb()))) <= 1, (c, expected)

    colors = ["red", "yellow", "green", "blue", "white"]
    v.set_config(colors=colors)
    samples(colors)
    v.set_config(color_mode="height", height_range=(-4, 4))
    samples(colors)
    v.set_config(colors=colors[::2])
    samples(palette(colors[::2]))
    v.set_config(colors=(), intensity_range=())
    theme.set_mode("light")
    light = palette(None)
    samples(light)
    theme.set_mode("dark")
    assert palette(None) != light
    samples(palette(None))
    if "--desktop" in sys.argv:
        assert v.backend == "rhi"
    for bad in ((2, 1), (2, 2), (float("nan"), 0)):
        with np.testing.assert_raises(ValueError):
            v.set_config(intensity_range=bad)
    v.close()
    v.deleteLater()
    QTest.qWait(10)
    print("[通过] 高度与强度逐段颜色、端点裁切、旧三色兼容和亮暗主题")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
