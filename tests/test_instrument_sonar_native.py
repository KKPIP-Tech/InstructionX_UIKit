# -*- coding: utf-8 -*-
"""时深、前视和侧扫声呐原生视口与软件参考的逐像素对照。"""

from datetime import timedelta
import os
from pathlib import Path
import sys
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 声呐 QRhi 回归需要真实桌面")
    raise SystemExit(0)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit._instruments.drawing import ink
from demo.instruments.catalog import _ENTRIES
from demo.manual.examples import lessons
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import distinct_screen_indices, dispose, expose, passive
from tests.test_instrument_echo_native import _client, pixels


def check_texture(window):
    surface = window._viewport
    assert surface and surface.rhi() and not surface._failed
    target = surface.grabFramebuffer()
    assert not target.isNull()
    dpr = window.devicePixelRatioF()
    expected = QImage(target.size(), QImage.Format_RGB32)
    expected.setDevicePixelRatio(dpr)
    expected.fill(ink("bg.base"))
    layer = window._echo_layer()
    if layer is not None:
        assert surface._state.uploaded is window._scan
        with QPainter(expected) as p:
            p.setRenderHint(QPainter.Antialiasing)
            for section in layer[1]:
                section.paint(p, dpr)
    else:
        assert surface._state.uploaded is None
    different = pixels(expected) != pixels(target)
    assert not different.any(), (target.size(), dpr, different.sum())


def steps(code, w):
    base = w.echo_frame()
    yield "初始"
    w.resize(771, 395)
    yield "缩放"
    ThemeManager.instance().set_mode("light")
    yield "亮色"
    QTest.keyClick(w, Qt.Key_Right)
    yield "选中"
    w.set_frozen(True)
    frozen = w._scan
    columns = {"R21": ("strength",), "R22": ("bins",), "R23": ("port", "starboard")}[code]

    def shifted(n):
        return dict(base) | {key: np.roll(np.asarray(base[key]), n, axis=1) for key in columns}

    w.set_echo_frame(shifted(5))
    assert w.is_frozen() and w._scan is frozen
    yield "冻结"
    w.set_frozen(False)
    assert w._scan is not frozen
    yield "恢复最新"
    w.set_echo_frame(shifted(9))
    w.set_echo_frame(shifted(13))
    yield "合并发布"
    if code == "R21":
        w.set_config(auto_range=False, range_m=17)
        yield "手动深度"
        start = base["at"][0]
        packet = dict(sensor="TX", datum="D", at=[start+timedelta(seconds=i) for i in (0, 1, 2, 18, 19)],
                      depth=[1, 2, 8], strength=[[1]*5, [0]*5, [3]*5], valid=[True, True, False, True, True])
        w.set_echo_frame(packet)
        yield "不等距缺口"
        w.set_echo_frame(dict(packet, strength=None, depth=[1, 4, 8, 2, 5]))
        assert w._scan and w._scan.levels is None
        yield "切回趋势"
    elif code == "R22":
        w.set_config(aspect="stretch")
        yield "非等比"
        w.set_echo_frame(dict(sensor="RX", ahead=[1, 2, 10, 30], depth=[1, 4, 6],
                              bins=[[0, 2, 3, 4]]*3, covered=[[True, False, True, True]]*3))
        yield "非等距覆盖"
    else:
        w.set_config(palette="echo", time_axis="up")
        yield "反向时间"
        w.set_echo_frame(dict(base, starboard=np.asarray(base["starboard"])[:, :77]))
        yield "两舷宽度不同"
        w.set_echo_frame(dict(base, starboard=None))
        yield "仅左舷"
        w.set_echo_frame(dict(base, port=None))
        yield "仅右舷"
    w.set_echo_frame(base)
    w.resize(391, 277)
    yield "窄窗"
    if code == "R23":
        for key in (Qt.Key_Right, Qt.Key_Left, Qt.Key_Right):
            QTest.keyClick(w, key)
            yield "切舷"
        w.set_echo_frame(dict(base, starboard=None))
        yield "当前舷无数据"
    w.set_echo_frame(None)
    yield "清空"
    w.hide()
    w.set_echo_frame(shifted(37))
    w.resize(912, 520)
    w.show()
    assert QTest.qWaitForWindowExposed(w, 4000)
    yield "隐藏恢复"
    w.setEnabled(False)
    yield "禁用"
    w.setEnabled(True)
    if w._viewport:
        w._viewport._fail("模拟设备失效")
    yield "软件回退"


def check(app, code, screen_index=0):
    references = []
    dpr = app.screens()[screen_index].devicePixelRatio()
    for backend in ("raster", "auto"):
        ThemeManager.instance().set_mode("dark")
        with patch.dict(os.environ, UIKIT_INSTRUMENT_BACKEND=backend):
            w = lessons()[_ENTRIES[code][0]].build()
        passive(w)
        w.setWindowFlag(Qt.FramelessWindowHint)
        w.setWindowFlag(Qt.WindowStaysOnBottomHint)
        expose(w, app.screens()[screen_index], 923, 546)
        QTest.qWait(140)
        surface = w._viewport
        for i, step in enumerate(steps(code, w)):
            QApplication.processEvents()
            QTest.qWait(70)
            assert w.devicePixelRatioF() == dpr, (code, step, w.devicePixelRatioF(), dpr)
            if backend == "auto" and step not in ("软件回退", "切回趋势", "清空", "当前舷无数据"):
                assert surface._state.uploaded is w._scan, (code, step)
            data = pixels(_client(w))
            frame = data.view(np.uint8).reshape(*data.shape, 4)[:, :, :3].copy()
            if backend == "raster":
                assert surface is None
                references.append(frame)
                continue
            if step == "软件回退":
                assert w._viewport is None and not isValid(surface)
                if sys.platform == "win32":
                    assert np.array_equal(frame, references[i])
            elif w.isEnabled():
                check_texture(w)
            # 最终窗口的文字分别采用次像素和灰阶抗锯齿，回波纹理本身必须完全一致。
            diff = abs(frame.astype(np.int16)-references[i]).max(axis=2)
            assert diff.mean() < 1.5 and (diff > 40).mean() < .01, (code, step, diff.mean(), (diff > 40).mean())
        dispose(w)
    print("[通过]", code, "缩放", dpr, len(references), "组声呐设备像素、复合画面、冻结、清空、恢复和失效")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        ThemeManager.instance().apply(app)
        for index in distinct_screen_indices(app):
            for code in ("R21", "R22", "R23"):
                check(app, code, index)
