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
from tests.perf.qt_workspace import distinct_screen_indices, dispose, expose, passive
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


def check_refresh(app, build, screen_index=0):
    """连续发布时对照完整前景，避免旧指引、矢量、单位或配准说明残留。"""
    w = build()
    head_up = build is head_up_display
    scene = w._scene if head_up else w
    base = w.frame() if head_up else w.view_state()
    passive(w)
    w.setWindowFlag(Qt.FramelessWindowHint)
    w.setWindowFlag(Qt.WindowStaysOnBottomHint)
    expose(w, app.screens()[screen_index], 1041, 609)
    QTest.qWait(160)
    assert scene._viewport and scene._painted_key
    partial = False
    changes = []
    scene.registration_changed.connect(changes.append)

    def change(key, **fields):
        return DataMap(dict(base[key], **fields), meta=base[key].meta)

    poses = ((2, 0), (-2, 4), (4, -5), (82, -44), (6, -28), (-22, 72), (-32, 162),
             (10, 0), (1, 0), (3, 0), (2, 0), (8, -5), (5, 50), (1, 0))
    for i, (pitch, roll) in enumerate(poses):
        if i == 9:
            w.resize(441, 357)
            QTest.qWait(50)
            changes.clear()
        if head_up:
            if i in (7, 10, 12):
                w.set_config(density={7: "full", 10: "minimal", 12: "normal"}[i])
            if i == 3:
                w.set_texts(ias="IAS", bank="BANK", hud_sim="SIM")
            # 合并同一轮事件循环里的连续发布，第二次必须清除上次实际绘制的内容。
            w.set_frame(dict(base, vector=(2, 1)))
            packet = dict(base, attitude=change("attitude", pitch=pitch, roll=roll),
                          airspeed=change("airspeed", ias=120+i),
                          vector=(i*2-15, -4) if i%3 else None)
            if i%4:
                packet.update(director=change("director", pitch=pitch, roll=roll,
                                              pitch_cmd=pitch-5, roll_cmd=roll+40))
            if i%2:
                packet.update(heading=change("heading", heading=340-i))
            w.set_frame(packet)
        else:
            scene._read_registration = i%3 == 0
            w.set_view_state(dict(base, pitch=-pitch, roll=-roll))
            w.set_view_state(dict(base, pitch=pitch, roll=roll, surface_id="SVS"+str(i)))
        assert scene.is_registered() and not changes
        rect = scene._foreground_damage(scene._foreground_key())
        partial |= rect is not None and not rect.isEmpty() and not rect.contains(scene.rect().topLeft())
        actual = _read(w)
        assert scene._viewport.painted_scene is scene._surface
        scene._invalidate()
        ref = _read(w)
        assert np.array_equal(actual, ref), (build.__name__, i, np.count_nonzero(actual != ref))
    assert partial
    dispose(w)
    print("[通过]", build.__name__, "合并输入、局部重绘与完整前景像素一致")


def check_frame_edges(actual, reference, dpr, step):
    """窄屏和再次显示时逐边找整行、整列的留白。整体差异小也可能裁掉一条边。"""
    # 平视面板的外框 3 加上视景的内部留边 2。避开外框圆角和中部标注。
    edge = round(5*dpr)
    delta = abs(actual.astype(np.int16)-reference).max(axis=2)
    for name, side in (("上", delta), ("右", delta[:, ::-1].T), ("下", delta[::-1]), ("左", delta.T)):
        bands = side[edge-1:edge+3, 2*edge:-2*edge]
        # 与整幅对照同用 40 的明显差异判据。任何一行都有至少九成像素不应发生明显变化。
        wrong = (bands > 40).mean(axis=1)
        assert np.all(wrong < .1), (step, dpr, name, wrong)


def verify(app, build, screen_index=0):
    dpr = app.screens()[screen_index].devicePixelRatio()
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
        expose(w, app.screens()[screen_index], 953, 554)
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
            assert w.devicePixelRatioF() == dpr, (build.__name__, n, w.devicePixelRatioF(), dpr)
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
            if head_up and n in (5, 6, 12, 13):
                check_frame_edges(actual, references[n], dpr, n)
            diff = abs(actual.astype(int)-references[n]).max(axis=2)
            assert diff.mean() < 1.5 and (diff > 40).mean() < .01, (
                build.__name__, n, diff.mean(), diff.max(), (diff > 40).mean())
            if n == 14 and sys.platform == "win32":
                assert not np.any(diff), "恢复软件绘制后与原始软件帧不一致"
        dispose(w)
    print("[通过]", build.__name__, "缩放", dpr, "旋转、窄窗切换、图源替换、配准错误、隐藏与设备恢复")


def verify_full_size(app, build):
    """在同一窗口来回切换直接标注和局部前景，核对配准与撤图。"""
    w = build()
    scene = w._scene if build is head_up_display else w
    base = w.frame() if w is not scene else w.view_state()
    passive(w)
    w.setWindowFlag(Qt.FramelessWindowHint)
    w.setWindowFlag(Qt.WindowStaysOnBottomHint)
    dpr = app.primaryScreen().devicePixelRatio()
    large = round(2120/dpr), round(1160/dpr)
    if any(a > b for a, b in zip(large, app.primaryScreen().size().toTuple())):
        dispose(w)
        print("[未验证]", build.__name__, "当前屏幕无法放入大视口")
        return
    try:
        expose(w, app.primaryScreen(), *large)
        assert w.devicePixelRatioF() == dpr and scene._large_surface(), (scene.size(), dpr)
        QTest.qWait(150)
        for i, (pitch, roll) in enumerate(((8, -4), (2, 18), (72, 128), (3, 4), (9, -30))):
            w.resize(*((728, 452) if i == 3 else large))
            QTest.qWait(80)
            if w is scene:
                scene.set_view_state(dict(base, pitch=pitch, roll=roll))
            else:
                pose = DataMap(dict(base["attitude"], pitch=pitch, roll=roll), meta=base["attitude"].meta)
                w.set_frame(dict(base, attitude=pose))
            actual = _read(w)
            assert scene._foreground.isHidden() == (i != 3)
            assert scene.is_registered() and scene._viewport.painted_scene is scene._surface
            if i != 3:
                # 画面来源、姿态和布局完全相同，仅将文字与符号切回独立 QWidget。
                with patch.object(type(scene), "_direct_marks", return_value=False):
                    scene._invalidate()
                    reference = _read(w)
                    assert not scene._foreground.isHidden()
                delta = abs(actual.astype(np.int16)-reference).max(2)
                assert delta.mean() < 1.5 and (delta>40).mean() < .01, (i, delta.mean(), (delta>40).mean())
                scene._invalidate()
                assert np.array_equal(actual, _read(w))
        scene.set_scene_visible(False)
        withdrawn = _read(w)
        assert not scene.is_registered() and scene._viewport.painted_scene is None
        assert not scene._foreground.isHidden() and (actual != withdrawn).any()
        print("[通过]", build.__name__, "真实大窗口、跨阈值调整、设备标注和撤图")
    finally:
        dispose(w)


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        ThemeManager.instance().apply(app)
        for index in distinct_screen_indices(app):
            for example in (synthetic_vision_view, head_up_display):
                verify(app, example, index)
                check_refresh(app, example, index)
        verify_full_size(app, synthetic_vision_view)
        verify_full_size(app, head_up_display)
