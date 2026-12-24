# -*- coding: utf-8 -*-
"""真实窗口核验外部投影、原有位图、错时撤图和设备失效。"""

import os
from pathlib import Path
import sys
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 合成视景 Canvas 需要真实桌面")
    raise SystemExit(0)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit._instruments.vision import raster_scene
from InstructionX_UIKit.components import DataMap, ProjectedScene
from demo.instruments.scene_provider import SceneProvider
from demo.manual.examples.instruments import head_up_display, synthetic_vision_view
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive
from tests.test_instrument_echo_native import _client, pixels


class Bitmap(QObject):
    """宿主仍可使用 QImage，且可在同步交付后安全复用自己的图像。"""

    ready = Signal(int, object, object)

    def __init__(self, parent):
        super().__init__(parent)
        self.source = SceneProvider(self)
        self.source.ready.connect(self.output)

    def request(self, state, revision):
        self.source.request(state, revision)

    def cancel(self, revision):
        self.source.cancel(revision)

    def output(self, revision, scene, registration):
        image = raster_scene(scene)
        self.ready.emit(revision, image, registration)
        image.fill(Qt.transparent)


def _read(w):
    QApplication.processEvents()
    QTest.qWait(90)
    arr = pixels(_client(w))
    return arr.view(np.uint8).reshape(*arr.shape, 4)[:, :, :3].copy()


def verify(app, build):
    references = {}
    poses = ((3, 0), (-2, 19), (7, -22), (0, 70), (-72, -112), (71, 135), (0, 0))
    for backend in ("raster", "auto"):
        with patch.dict(os.environ, UIKIT_INSTRUMENT_BACKEND=backend):
            ThemeManager.instance().set_mode("dark")
            w = build()
        head_up = build is head_up_display
        scene = w._scene if head_up else w
        base = w.frame() if head_up else w.view_state()
        passive(w)
        w.setWindowFlag(Qt.FramelessWindowHint)
        w.setWindowFlag(Qt.WindowStaysOnBottomHint)
        w.setScreen(app.primaryScreen())
        w.resize(953, 554)
        w.show()
        assert QTest.qWaitForWindowExposed(w, 4000)
        QTest.qWait(140)
        viewport = scene._viewport

        def pose(pitch, roll, source):
            if head_up:
                attitude = DataMap(dict(base["attitude"], pitch=pitch, roll=roll), meta=base["attitude"].meta)
                w.set_frame(dict(base, attitude=attitude, scene_id=source))
            else:
                w.set_view_state(dict(base, pitch=pitch, roll=roll, surface_id=source))

        for n in range(15):
            if n < len(poses):
                if n == 5:
                    ThemeManager.instance().set_mode("light")
                if n == 6:
                    w.resize(451, 356)
                pose(*poses[n], "SVS")
            elif n == 7:
                pose(7, 3, "late")
            elif n == 8:
                pose(4, 0, "mismatch")
            elif n == 9:
                pose(3, 1, "SVS")
                w.set_provider(Bitmap(w))
            elif n == 10:
                w.set_provider(SceneProvider(w))
                w.setEnabled(False)
            elif n == 11:
                w.setEnabled(True)
                scene.set_scene_visible(False)
            elif n == 12:
                scene.set_scene_visible(True)
                w.hide()
                assert not scene.is_registered() and scene._surface is None
                if viewport:
                    assert viewport.painted_scene is None
                w.resize(908, 536)
                w.show()
                assert QTest.qWaitForWindowExposed(w, 4000)
            elif n == 13:
                QTest.keyClick(w, Qt.Key_D if head_up else Qt.Key_Tab)
            elif viewport:
                viewport._fail("模拟设备失效")
            actual = _read(w)
            aligned = n not in (7, 8, 11)
            assert scene.is_registered() == aligned, (build, n, scene.surface_status())
            if backend == "raster":
                assert viewport is None
                references[n] = actual
                continue
            if n == 14:
                assert scene._viewport is None and not isValid(viewport)
            else:
                assert scene._viewport is viewport and not viewport._failed and viewport.rhi()
                if aligned and n not in (9, 10):
                    assert isinstance(scene._surface, ProjectedScene) and viewport.painted_scene is scene._surface
                else:
                    assert viewport.painted_scene is None
            diff = abs(actual.astype(int)-references[n]).max(axis=2)
            assert diff.mean() < 1.5 and (diff > 40).mean() < .01, (
                build.__name__, n, diff.mean(), diff.max(), (diff > 40).mean())
            if n == 14 and sys.platform == "win32":
                assert not np.any(diff), "恢复软件绘制后与原始软件帧不一致"
        dispose(w)
    print("[通过]", build.__name__, "旋转、窄窗切换、图源替换、配准错误、隐藏与设备恢复")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        ThemeManager.instance().apply(app)
        verify(app, synthetic_vision_view)
        verify(app, head_up_display)
