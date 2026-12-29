# -*- coding: utf-8 -*-
"""校核整像素、亚像素及跨倍率的深度和原始位置。--desktop 复核 QRhi 的两条点径路径。"""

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

from PySide6.QtGui import QImage
from InstructionX_UIKit.spatial import Camera, CloudBlock, SpatialScene


def inspect(view, diameter, expected, positions, colour):
    view.set_config(color_mode="rgb", point_size=diameter)
    QTest.qWait(35)
    image = view.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[:, :, :3]
    assert image.size() == view.size()*view.devicePixelRatioF()
    for (x, y), rgb in zip(positions, colour):
        u, v = int(x), int(y)
        patch = pixels[v-5:v+6, u-5:u+6]
        dy, dx = np.nonzero((patch == rgb).all(axis=2))
        assert len(dx) == expected**2, (diameter, (x, y), len(dx), rgb, view.diagnostics()["failure"])
        assert abs(dx.mean()+u-4.5-x) <= .51 and abs(dy.mean()+v-4.5-y) <= .51
    return pixels.copy()


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.setWindowFlag(Qt.WindowStaysOnBottomHint)
    view.resize(624, 384)
    view.show()
    QTest.qWait(80)
    dpr = view.devicePixelRatioF()
    camera = Camera(view.width(), view.height()).view(1)
    view.set_camera(camera)
    xy = [(u+x, v+y) for u, x in ((92, .125), (194, .875), (325, .3125), (475, .625))
          for v, y in ((130, .125), (192, .375), (251, .75))]
    coords = [camera.ground(x/dpr, y/dpr, 2.) for x, y in xy]
    back = [camera.ground(x/dpr, y/dpr, -1.) for x, y in xy]
    rgb = [(11*i+61, 202-i, 121+i) for i in range(len(coords))]
    view.set_scene(SpatialScene(clouds=(CloudBlock.from_xyz("samples", coords+back,
                                     rgb=rgb+[(225, 11, 10)]*len(xy)),)))
    single = inspect(view, 1., 1, xy, rgb)
    before = view.diagnostics().get("uploaded_bytes")
    # 路径选择使用 Python 浮点数，上传的 float32 都等于一个物理像素。
    if "--desktop" in sys.argv:
        assert view.backend == "rhi"
        quad = inspect(view, 1.+1.e-10, 1, xy, rgb)
        for u, v in xy:
            x, y = int(u), int(v)
            assert np.array_equal(single[y-5:y+6, x-5:x+6], quad[y-5:y+6, x-5:x+6])
        assert set(view._surface.state.pipelines) == {False, True}
    for diameter in (2, 3, 4):
        inspect(view, diameter, diameter, xy, rgb)
    assert before == view.diagnostics().get("uploaded_bytes")
    for i, (x, y) in enumerate(xy):
        hit = view.pick(x/dpr, y/dpr, radius=0.)
        assert hit.source_id == i and abs(hit.point[2]-2.) < 1.e-5
    print(f"[通过] {view.backend}，DPR {dpr:g}，12 组位置、点径、遮挡和原始编号")
    view.close()
    view.deleteLater()
    QTest.qWait(15)


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
