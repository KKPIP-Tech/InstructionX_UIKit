# -*- coding: utf-8 -*-
"""核对组合仪表最后呈现的画面、命中、图层切换、软件回退与缓存归属。"""

import os
from pathlib import Path
import sys
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 仪表 Canvas 对照需要真实桌面")
    raise SystemExit(0)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit import ThemeManager, accessibility_state
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import FlightDirector
from tests.perf.instrument_load import Load
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive, send_mouse
from tests.test_instrument_echo_native import _client, pixels


def read(window):
    QApplication.processEvents()
    QTest.qWait(65)
    return pixels(_client(window))


def compare(panel):
    actual = read(panel)
    view = panel._panel_surface
    assert view is not None and view.isVisible() and not view._failed
    assert view.painted_frame is panel.frame()
    assert view.geometry() == panel.rect() and view.devicePixelRatioF() == panel.devicePixelRatioF()
    cache = panel.window()._uikit_chart_labels
    assert 0 < cache._bytes <= cache.MAX_BYTES and 0 < len(cache._labels) <= cache.MAX_LABELS
    ref = QImage(actual.shape[1], actual.shape[0], QImage.Format_RGB32)
    ref.setDevicePixelRatio(panel.devicePixelRatioF())
    with QPainter(ref) as p:
        p.fillRect(panel.rect(), ink("bg.base"))
        panel._paint_foreground(p, None)
        for child in panel._parts.values():
            if child.isVisible():
                p.save()
                p.translate(child.x(), child.y())
                child._paint_foreground(p, None)
                p.restore()
    # 同一布局用完整软件绘制对照，允许字形基线和轮廓有少量亚像素偏移。
    expected = pixels(ref)
    rgb = lambda arr: arr.view(np.uint8).reshape(*arr.shape, 4)[:, :, :3].astype(np.int16)
    error = abs(rgb(actual)-rgb(expected))
    detail = (panel._title, panel.size(), error.mean(), (error.max(2)>90).mean())
    # 一像素宽轮廓占比与设备像素比成反比。大偏差面积在所有屏幕上都限于 1.5%。
    assert error.mean()*panel.devicePixelRatioF() < 2.5 and (error.max(2)>90).mean() < .015, detail
    for role in ("instrument.sky", "instrument.ground", "instrument.actual", "instrument.airframe"):
        color = ink(role).rgb()
        mask = expected == color
        if mask.sum() > 1200:
            # 每个实色像素须在同处或相邻设备像素找到相同颜色，另做总误差检查。
            target = np.asarray(ink(role).getRgb()[:3][::-1], dtype=np.int16)
            y, x = np.nonzero(mask)
            match = error[y, x].max(1) <= 24
            if not match.all():
                idx = np.nonzero(~match)[0]
                matches = rgb(actual)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        adjacent = matches[(y[idx]+dy).clip(0, len(actual)-1),
                                           (x[idx]+dx).clip(0, actual.shape[1]-1)]
                        match[idx] |= abs(adjacent-target).max(1) <= 24
            assert match.mean() >= .97, (role, detail, match.mean())
    return actual


def check(app, code):
    load = Load(code)
    panel = load.view
    passive(panel)
    panel.setWindowFlag(Qt.FramelessWindowHint)
    panel.setWindowFlag(Qt.WindowStaysOnBottomHint)
    if hasattr(panel, "set_reduced_motion"):
        panel.set_reduced_motion(True)
    try:
        screens = app.screens()
        sizes = ((1181, 724), (1043, 665), (1372, 833))
        for i, (width, height) in enumerate(sizes):
            ThemeManager.instance().set_mode("light" if i == 1 else "dark")
            if app.platformName().startswith("wayland"):
                panel.resize(width, height)
                panel.show()
                assert QTest.qWaitForWindowExposed(panel, 4000)
            else:
                expose(panel, screens[i % len(screens)], width, height)
            before = compare(panel)
            load.send(load.payload(i*140+1))
            load.send(load.payload(i*140+84))
            current = compare(panel)
            assert (current != before).sum() > 100
            if code in ("B01", "B02"):
                part = panel.instrument("attitude")
                frame = dict(panel.frame())
                panel.reset_stream()
                panel.set_frame(dict(frame, attitude={"pitch": -10, "roll": 148}))
                assert part._value("roll") == 148
                compare(panel)
                panel.set_frame(dict(frame, attitude={"pitch": 85, "roll": -32}))
                compare(panel)
                panel.set_frame(dict(frame, attitude=None))
                assert part.quality("roll") == "missing"
                compare(panel)
                panel.set_frame(frame)
                compare(panel)
            panel.resize(492, 329 if code != "B08" else 310)
            compact = read(panel)
            assert panel._compact() and panel._panel_surface.isHidden()
            assert (compact != ink("bg.base").rgb()).sum() > 500
            panel.resize(width, height)
            compare(panel)

        # 不抢系统焦点，定向验证最外圈没有被内部表位的裁剪框截去。
        with patch.object(type(panel), "hasFocus", return_value=True):
            panel.update()
            focused = compare(panel)
            center = focused[0, focused.shape[1]//2]
            assert (int(center) & 0xffffff) != (ink("bg.base").rgb() & 0xffffff)
        panel.update()
        panel.setEnabled(False)
        compare(panel)
        panel.setEnabled(True)
        if code == "B01":
            target = panel.instrument("attitude")
            center = target.geometry().center()
            assert panel.childAt(center) is target
            send_mouse(target, QEvent.MouseButtonPress, panel.mapToGlobal(center))
            send_mouse(target, QEvent.MouseButtonRelease, panel.mapToGlobal(center))
            assert panel.focused_instrument() == "attitude"
            QTest.keyClick(panel, Qt.Key_Return)
            assert panel._zoomed == "attitude"
            compare(panel)
            QTest.keyClick(panel, Qt.Key_Escape)
            assert panel._zoomed is None
            compare(panel)
        elif code == "B02":
            target = panel
            QTest.keyClick(panel, Qt.Key_Return)
            assert panel._inspecting
            compare(panel)
            QTest.keyClick(panel, Qt.Key_Escape)
            compare(panel)
        elif code == "B08":
            target = None
            load.verify(364)
            assert panel.selected_engine() and panel.selected_alert()
            for key, field in ((Qt.Key_Space, "_open_engine"), (Qt.Key_Return, "_open_event")):
                before = compare(panel)
                QTest.keyClick(panel, key)
                assert getattr(panel, field) and (before != compare(panel)).any()
                QTest.keyClick(panel, Qt.Key_Escape)
                assert not getattr(panel, field)
                compare(panel)
        elif code == "B14":
            target = None
            active = panel.selected_axis()
            before = compare(panel)
            QTest.keyClick(panel, Qt.Key_Down)
            assert panel.selected_axis() != active and (before != compare(panel)).any()
            QTest.keyClick(panel, Qt.Key_Plus)
            compare(panel)
        else:
            target = None
            panel.set_config(orientation="north_up")
            compare(panel)
            before = compare(panel)
            panel.instrument("speed").set_texts(speed_over_ground="SOG")
            assert (before != compare(panel)).any()
        if target is not None:
            overlay = target.add_layer(FlightDirector())
            overlay.set_data(dict(pitch=5, roll=10, pitch_cmd=0, roll_cmd=20, mode="FD1", active=True))
            first = read(panel)
            assert panel._panel_surface.isHidden()
            overlay.set_data(dict(pitch=5, roll=10, pitch_cmd=8, roll_cmd=-5, mode="FD1", active=True))
            assert (first != read(panel)).any()
            target.remove_layer(overlay)
            compare(panel)
        panel.set_frame(None)
        compare(panel)
        load.send(load.payload(500))
        compare(panel)
        view = panel._panel_surface
        with patch("InstructionX_UIKit._instruments.panels.logging.getLogger"):
            view._fail("主动测试回退")
            read(panel)
        assert panel._panel_surface is None and not isValid(view)
        assert all(c._panel_surface is None for c in panel._parts.values())
        previous = read(panel)
        load.send(load.payload(580))
        assert (previous != read(panel)).any()
        assert accessibility_state(panel)["name"]
        print("[通过]", code, "双主题、连续快照、紧凑布局、表位交互、清空和设备回退")
    finally:
        dispose(panel)


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        for code in ("B01", "B02", "B03", "B08", "B14"):
            check(app, code)
        with patch.dict(os.environ, UIKIT_INSTRUMENT_BACKEND="raster"):
            panel = Load("B01").view
            assert panel._panel_surface is None
            dispose(panel)


if __name__ == "__main__":
    main()
