# -*- coding: utf-8 -*-
"""画面外的椭圆中心仍可能有可见像素。分页、渲染和滤波参数须一致。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import (
    BlockInfo, Camera, GaussianBlock, GaussianPolicy, SceneIndex, SpatialScene,
)
from InstructionX_UIKit.spatial.render import snapshot


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.resize(320, 240)
    view.show()
    view.set_camera(replace(Camera(320, 240).view(1), target=(0., 0., 0.), span=(3.2, 2.4)))
    cam = view.camera
    x, y = view.width()+6., view.height()/2
    p = cam.ground(x, y, 0.)
    assert p and abs(cam.project(p)[0]-x) < 1.e-5
    block = GaussianBlock.from_rgb("edge", [p], [[.0001]*3], [[0., 0., 0., 1.]],
                                   [1.], [[1., 0., 0.]])
    normal = GaussianPolicy()
    spread = replace(normal, min_variance=(7.*view.devicePixelRatioF())**2)
    view.set_scene(SpatialScene(gaussians=(block,)))
    QTest.qWait(20)
    assert not snapshot(view).gaussians
    view.set_gaussian_policy(spread)
    assert snapshot(view).gaussians == (block,)

    def right_pixel():
        QTest.qWait(50)
        image = view.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
        return image.pixelColor(image.width()-1, image.height()//2)

    expected = right_pixel()
    assert expected.red() > expected.green()+100, expected
    view.set_gaussian_policy(normal)
    view.set_scene(SpatialScene(revision=1))
    requested = []
    view.blocks_requested.connect(requested.extend)
    # 索引只含实际几何边界。屏幕支撑范围归组件处理。
    view.set_scene_index(SceneIndex((BlockInfo(block.block_id, block.bounds, 1, kind="gaussian"),)))
    app.processEvents()
    assert not requested
    view.set_gaussian_policy(spread)
    QTest.qWait(25)
    assert len(requested) == 1
    assert view.submit_gaussian_blocks([(requested[0], block)]) == 1
    QTest.qWait(90)
    assert right_pixel() == expected
    view.set_gaussian_policy(normal)
    assert right_pixel() != expected
    assert not snapshot(view).gaussians
    view.close()
    view.deleteLater()
    QTest.qWait(20)
    print("[通过] 视口边缘的投影滤波、按需加载与恢复默认范围")


if __name__ == "__main__":
    main()
