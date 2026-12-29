# -*- coding: utf-8 -*-
"""独立视口的物理像素、颜色、会话、热切换和静态上传。--desktop 额外验证真实设备。"""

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
from InstructionX_UIKit import set_language
from InstructionX_UIKit.spatial import CloudBlock, SpatialScene, Camera, SceneDelta, FrameMeta
from InstructionX_UIKit.spatial.device import shader


def main():
    desktop = "--desktop" in sys.argv
    app = QApplication.instance() or QApplication([])
    view = SpatialView(backend="rhi" if desktop else "raster")
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(420, 300)
    view.set_texts({"empty": "∅"})
    view.show()
    QTest.qWait(60)
    assert not view.fit_scene()
    set_language("en", root=view)
    assert view.accessibleName() == "Spatial view"
    set_language("zh_CN", root=view)
    assert view.accessibleName() == "空间视图"
    for name in ("cloud.vert", "cloud.frag", "quad.vert"):
        assert shader(name).isValid()
    view.activate_session("s", "one")
    b = CloudBlock.from_xyz("p", [[0, 0, 3], [0, 0, 1], [1, 0, 1]],
                            rgb=np.eye(3), intensity=[.1, .3, .5])
    meta = FrameMeta(source="s", session="one")
    scene = SpatialScene(meta, 10, 1, clouds=(b,))
    view.set_scene(scene)
    view.set_camera(Camera(420, 300).view(1))
    view.set_config(color_mode="rgb", point_size=6)

    def center():
        QTest.qWait(30)
        img = view.grab().toImage()
        assert img.width() == round(view.width()*view.devicePixelRatioF())
        return img.pixelColor(img.width()//2, img.height()//2).getRgb()[:3]

    assert center() == (255, 0, 0), view.diagnostics()
    if desktop:
        assert view.backend == "rhi", view.diagnostics()
        upload = view.diagnostics()["uploaded_bytes"]
        assert upload > 0
        view.set_camera(view.camera.pan(5000, 5000))
        assert center() != (255, 0, 0)
        view.set_camera(Camera(420, 300).view(1))
        assert center() == (255, 0, 0)
        assert view.diagnostics()["uploaded_bytes"] == upload
    view.set_layer_visible("cloud", False)
    assert center() != (255, 0, 0)
    view.set_layer_visible("cloud", True)
    view.rebuild_surface()
    assert center() == (255, 0, 0)
    messages = []
    view.resync_requested.connect(messages.append)
    assert not view.apply_delta(SceneDelta(0, 1, 20, meta))
    assert not view.apply_delta(SceneDelta(1, 2, 20, meta)) and view.scene is scene
    assert messages == ["base_revision"]
    view.set_scene(scene)
    assert view.apply_delta(SceneDelta(1, 2, 20, meta, remove=("p",)))
    assert not view.scene.clouds
    view.reset_stream()
    view.hide()
    assert not view.diagnostics()["active"]
    print("[通过] 物理像素、深度、主题文案、地图修订与设备重建", view.diagnostics())
    view.deleteLater()
    QTest.qWait(10)


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
