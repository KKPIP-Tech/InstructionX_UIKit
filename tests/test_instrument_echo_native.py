# -*- coding: utf-8 -*-
"""真实回波纹理回读与双精度软件参考逐像素对照，独立于性能计时。"""

import os
from pathlib import Path
import sys

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 回波 QRhi 回归需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit._instruments.echo import EchoGrid, PolarView
from InstructionX_UIKit._instruments.echo_rhi import EchoLayer, EchoSurface
from tests.instrument_page import check_focus_frame
from tests.perf.qt_workspace import dispose, passive
from tests.perf.qt_window_check import checked_callbacks


class Window(QWidget):
    layer = None

    def _echo_layer(self):
        return self.layer


def pixels(img):
    image = img.convertToFormat(QImage.Format_RGB32)
    return np.frombuffer(image.constBits(), np.uint32).reshape(image.height(), image.width()).copy()


def check_delta(layer, actual, dpr):
    """限制总误差，并确认每一个差异仅位于门或束的边界。"""
    ref = QImage(actual.size(), QImage.Format_RGB32)
    ref.setDevicePixelRatio(dpr)
    v, grid = layer.view, layer.grid
    ref.fill(ink("bg.muted" if v.full else "bg.base"))
    with QPainter(ref) as p:
        p.drawImage(QPointF(), grid.image(v, layer.box, dpr))
    different = pixels(actual) != pixels(ref)
    y, x = np.where(different)
    assert different.mean() < .00015, (grid.rows, grid.cols, v.angle, different.mean())
    dx, dy = (x+.5)/dpr-v.center.x(), (y+.5)/dpr-v.center.y()
    radius = np.hypot(dx, dy) / v.radius
    angle = np.degrees(np.arctan2(dx, -dy)) - v.angle
    if v.full:
        row = (angle % 360) * grid.rows / 360
        edge = np.zeros_like(angle, bool)
    else:
        mid = (v.start+v.stop) / 2
        angle = ((-angle if v.vertical else angle) - mid + 180) % 360 + mid - 180
        row = (angle-v.start) * (grid.rows-1) / (v.stop-v.start)
        edge = np.minimum(abs(angle-v.start), abs(angle-v.stop)) < .0002
    col = radius*grid.cols
    assert np.all(edge | (abs(row % 1 - .5) < .001) | (abs(col-np.rint(col)) < .001))
    return len(x)


def check_projection(app):
    w = Window()
    passive(w)
    w.setWindowFlag(Qt.FramelessWindowHint)
    w.setWindowFlag(Qt.WindowStaysOnBottomHint)
    w.setScreen(app.primaryScreen())
    w.resize(523, 377)
    surface = EchoSurface(w)
    failures = []
    surface.failed.connect(failures.append)
    surface.setGeometry(w.rect())
    w.show()
    assert QTest.qWaitForWindowExposed(w, 4000)
    QTest.qWait(150)
    rng = np.random.default_rng(314)
    cases = ((161, 104, False, False, 0), (7, 3, False, True, 90),
             (30, 13, True, False, 259), (720, 192, True, False, 275.47),
             (49, 91, False, False, -120), (1, 1, True, False, 0),
             (1, 2, False, True, 280), (9, 131, False, False, 8.25))
    total = 0
    for rows, cols, full, vertical, angle in cases:
        for mode in ("dark", "light"):
            ThemeManager.instance().set_mode(mode)
            data = rng.integers(0, 5, (rows, cols), dtype=np.uint8)
            valid = rng.random(data.shape) > .32
            reason = np.where(rng.random(data.shape) > .43, "blocked", "")
            view = PolarView(QPointF(280.2, 180.5), 166.3, 30, angle, full, -68, 70, vertical)
            w.layer = EchoLayer(EchoGrid(data, valid, reason), view, QRectF(w.rect()))
            surface.update()
            app.processEvents()
            assert not failures, failures
            total += check_delta(w.layer, surface.grabFramebuffer(), w.devicePixelRatioF())
            assert surface._state.uploaded is w.layer.grid
    w.layer = None
    surface.update()
    app.processEvents()
    assert np.all(pixels(surface.grabFramebuffer()) == ink("bg.base").rgba())
    assert surface._state.uploaded is None
    assert not failures, failures
    api = surface.rhi().backendName()
    print(f"[通过] {api} 全周、跨北、扇面、剖面、遮挡和清空，16 组边界差异合计 {total} 像素")
    dispose(w)
    assert surface._state.device is None


def _client(w):
    if sys.platform == "win32":
        from tests.perf.native_screen import read_window_client
        return read_window_client(w)
    return w.grab().toImage()


def check_integration(app):
    """比较两条路径的最终画面，覆盖游标、清空、设备故障回退和同帧更新。"""
    from unittest.mock import patch
    from shiboken6 import isValid
    from demo.instruments.catalog import _ENTRIES
    from demo.manual.examples import lessons
    from demo.instruments.scans import marine, weather

    for code in ("R01", "R02", "B10"):
        data = weather() if code == "R01" else marine()
        references = {}
        for backend in ("raster", "auto"):
            with patch.dict(os.environ, UIKIT_INSTRUMENT_BACKEND=backend):
                w = lessons()[_ENTRIES[code][0]].build()
            passive(w)
            w.setWindowFlag(Qt.FramelessWindowHint)
            w.setWindowFlag(Qt.WindowStaysOnBottomHint)
            w.setScreen(app.primaryScreen())
            w.resize(910, 536)
            w.show()
            assert QTest.qWaitForWindowExposed(w, 4000)
            view = w if code.startswith("R") else w.instrument("radar")
            surface = view._viewport
            assert (surface is None) == (backend == "raster")
            for step in range(6):
                if step == 0:
                    ThemeManager.instance().set_mode("dark")
                elif step == 1:
                    if code == "B10":
                        w.set_frame(dict(w.frame(), radar=data))
                    else:
                        view.set_echo_frame(data)
                    view.set_cursor(12, 2.4)
                elif step == 2:
                    if code == "R01":
                        view.set_slice("vertical", data)
                        view.set_config(projection="vertical")
                    else:
                        view.set_view_state({"orientation": "heading", "range_nm": 9})
                    ThemeManager.instance().set_mode("light")
                elif step == 3:
                    QTest.keyClick(view, Qt.Key_Return)
                elif step == 4:
                    QTest.keyClick(view, Qt.Key_Escape)
                    view.set_echo_frame(None)
                else:
                    if code == "B10":
                        w.set_frame(dict(w.frame(), radar=data))
                    else:
                        view.set_echo_frame(data)
                    if surface is not None:
                        surface._fail("模拟绘制设备不可用")
                QTest.qWait(90)
                img = _client(w)
                assert not img.isNull()
                rgb = pixels(img).view(np.uint8).reshape(img.height(), img.width(), 4)[:, :, :3]
                if backend == "raster":
                    references[step] = rgb.copy()
                else:
                    diff = abs(rgb.astype(int)-references[step]).max(axis=2)
                    assert diff.mean() < 1.4 and (diff > 40).mean() < .01, (
                        code, step, diff.mean(), (diff > 40).mean())
                    if step < 5:
                        assert not surface._failed and view._viewport is surface
                    else:
                        assert view._viewport is None and not isValid(surface)
            dispose(w)
        print("[通过]", code, "原生窗口和软件对照、切片、量程、详情、清空与回退")


def check_navigation(app):
    """比较同一视口、底图和各类缺省值，只有口径一致的气象叠层才能出现。"""
    from unittest.mock import patch
    from demo.manual.examples.instruments import navigation_display
    from demo.instruments.scans import weather
    from InstructionX_UIKit.components import EchoFrame, FrameMeta

    expected = {}
    for backend in ("raster", "auto"):
        with patch.dict(os.environ, UIKIT_INSTRUMENT_BACKEND=backend):
            w = navigation_display()
        passive(w)
        w.setWindowFlag(Qt.FramelessWindowHint)
        w.setWindowFlag(Qt.WindowStaysOnBottomHint)
        w.setScreen(app.primaryScreen())
        w.resize(947, 511)
        w.show()
        assert QTest.qWaitForWindowExposed(w, 4000)
        view = w.instrument("map_data")
        base = w.frame()
        for step in range(11):
            if step == 0:
                ThemeManager.instance().set_mode("dark")
            elif step == 1:
                w.set_frame(dict(base, radar=dict(weather(), range=18)))
            elif step == 2:
                w.set_config(orientation="north_up")
            elif step == 3:
                w.set_config(range_nm=12)
            elif step == 4:
                w.set_config(show_weather=False)
            elif step == 5:
                w.set_config(show_weather=True)
                w.set_frame(dict(base, map_data=dict(base["map_data"], surface_id="empty")))
            elif step == 6:
                w.set_frame(dict(base, radar=None))
            elif step == 7:
                w.set_frame(base)
                ThemeManager.instance().set_mode("light")
            elif step == 8:
                w.resize(525, 322)
            elif step == 9:
                w.set_frame(dict(base, heading=None))
            else:
                expired = EchoFrame(base["radar"], meta=FrameMeta(quality="stale"))
                w.set_frame(dict(base, radar=expired))
            app.processEvents()
            QTest.qWait(85)
            assert w._available("radar") == (step not in (4, 6, 9, 10)), step
            assert (view.map_transform() is None) == (step == 5), step
            img = _client(w)
            rgb = pixels(img).view(np.uint8).reshape(img.height(), img.width(), 4)[:, :, :3]
            if backend == "raster":
                expected[step] = rgb.copy()
                assert view._viewport is None
            else:
                assert view._viewport is not None and not view._viewport._failed
                assert (view._viewport._state.uploaded is not None) == w._available("radar")
                diff = abs(rgb.astype(int)-expected[step]).max(axis=2)
                assert diff.mean() < 1.5 and (diff > 40).mean() < .01, (
                    step, diff.mean(), (diff > 40).mean())
        dispose(w)
    print("[通过] B04 气象叠层、无覆盖、过期撤图、混合方向和两种面板宽度")


def check_turning(app):
    """在同一设备的原生客户区比较局部更新和完整重画，包括跨北、变号与隐藏侧栏。"""
    from PySide6.QtCore import QEvent, QObject
    from InstructionX_UIKit.components import MarineRadar, EchoFrame
    from demo.instruments.scans import marine

    class Inspect(QObject):
        partial = 0

        def eventFilter(self, watched, event):
            if event.type() == QEvent.Paint and not event.region().contains(watched.rect().topLeft()):
                self.partial += 1
            return False

    w = MarineRadar()
    passive(w)
    w.setFocusPolicy(Qt.NoFocus)
    w.setWindowFlag(Qt.FramelessWindowHint)
    w.setWindowFlag(Qt.WindowStaysOnBottomHint)
    w.setScreen(app.primaryScreen())
    w.resize(953, 554)
    data = EchoFrame(marine())
    w.set_echo_frame(data)
    w.show()
    assert QTest.qWaitForWindowExposed(w, 4000)
    QTest.qWait(140)
    counter = Inspect(w)
    w._foreground.installEventFilter(counter)
    for n, heading in enumerate((90, 87, 315, 0, 1, 179, 180, 196, 270, 311, 359, 1, 303, None, 16)):
        if n == 8:
            w.resize(438, 416)
            QTest.qWait(90)
        w.set_echo_frame(dict(data, heading=((heading or 0)+90) % 360))
        w.set_echo_frame(dict(data, heading=heading, intensity=np.roll(data["intensity"], n, axis=1),
                              scan_id="A" if n > 8 else "WX"))
        QTest.qWait(75)
        assert w._viewport._state.uploaded is w._grid
        actual = pixels(_client(w))
        w._invalidate()
        QTest.qWait(75)
        assert np.array_equal(actual, pixels(_client(w))), heading
    assert counter.partial >= 8, counter.partial
    dispose(w)
    print("[通过] R02 跨北转向、艏向缺测与多次发布后局部标注和整图逐像素一致")


def check_target_motion(app):
    """在同窗雷达和海图之间切换目标，验证历史标记和航段不会残留。"""
    from PySide6.QtCore import QEvent, QObject
    from demo.instruments.catalog import _ENTRIES
    from demo.manual.examples import lessons

    class Paints(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Paint:
                widths[obj] = event.rect().width()
            return False

    w = lessons()[_ENTRIES["B10"][0]].build()
    passive(w)
    w.setWindowFlag(Qt.FramelessWindowHint)
    w.setWindowFlag(Qt.WindowStaysOnBottomHint)
    w.setScreen(app.primaryScreen())
    w.resize(1242, 679)
    data = w.frame()
    w.show()
    assert QTest.qWaitForWindowExposed(w, 4000)
    QTest.qWait(150)
    view, chart = w.instrument("radar"), w.instrument("chart")
    fore = view._foreground
    audit = Paints(w)
    fore.installEventFilter(audit)
    chart.installEventFilter(audit)
    for i, direction in enumerate((90, 87, 315, 0, 1, 179, 180, 196, 270, 311, 359, 1, 303)):
        widths = {}
        scan = dict(data["radar"], heading=direction)
        tiles = dict(data["chart"], heading=direction)
        tracks = dict(data["tracks"])
        if i == 3:
            tracks["tracks"] = tuple(dict(t, speed=20, course=134, state="lost") for t in tracks["tracks"])
        elif i == 4:
            tracks["tracks"] = ()
        elif i == 5:
            tiles.update(own=None)
        elif i == 6:
            tiles["route"] = ()
        elif i == 7:
            tracks["tracks"] = tuple(dict(t, pos=(37.801, -122.374)) for t in tracks["tracks"])
        elif i == 8:
            QTest.keyClick(w, Qt.Key_Down)
        elif i == 9:
            QTest.keyClick(w, Qt.Key_Escape)
        elif i == 11:
            chart.set_config(orientation="heading")
        w.set_frame(dict(data, radar=scan, chart=tiles, tracks=tracks))
        QTest.qWait(80)
        if i == 1:
            assert widths[chart] <= 50 and widths[fore] < fore.width()
        if i in (3, 4, 5, 6, 7, 11):
            assert widths[chart] == chart.width()
        if i in (3, 4, 7):
            assert widths[fore] == fore.width()
        actual = pixels(_client(w))
        assert not view._defer_data_update and not chart._defer_data_update
        view._invalidate()
        chart._invalidate()
        w.update()
        QTest.qWait(80)
        expected = pixels(_client(w))
        assert np.array_equal(actual, expected), (i, np.count_nonzero(actual != expected))
    dispose(w)
    print("[通过] B10 目标移动、丢失、选中、位置缺测和海图旋转与完整画面逐像素一致")


def check_latest(app):
    """同窗连续回波保持活动，变更游标值、扫描号或可见交通时立即恢复标注。"""
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QVBoxLayout
    from demo.instruments.catalog import _ENTRIES
    from demo.manual.examples import lessons
    from demo.instruments.scans import marine, weather

    class Count(QObject):
        paints = 0

        def eventFilter(self, watched, event):
            if event.type() == QEvent.Paint:
                self.paints += 1
            return False

    for code in ("R01", "R02", "B04"):
        w = QWidget()
        passive(w)
        w.setWindowFlag(Qt.FramelessWindowHint)
        w.setWindowFlag(Qt.WindowStaysOnBottomHint)
        w.setScreen(app.primaryScreen())
        child = lessons()[_ENTRIES[code][0]].build()
        QVBoxLayout(w).addWidget(child)
        view = child.instrument("map_data") if code == "B04" else child
        radar = child.instrument("radar") if code == "B04" else view
        data = marine() if code == "R02" else weather()
        if code == "B04":
            data["range"] = 18
            base = child.frame()

        def send(packet):
            if code == "B04":
                child.set_frame(dict(base, radar=packet))
            else:
                view.set_echo_frame(packet)

        def settle():
            app.processEvents()
            QTest.qWait(85)
            assert view._viewport._state.uploaded is radar._grid
            assert not view._viewport._sync.pending

        w.resize(962, 552)
        w.show()
        assert QTest.qWaitForWindowExposed(w, 4000)
        count = Count(w)
        view._foreground.installEventFilter(count)
        send(data)
        settle()
        before = _client(w)
        count.paints = 0
        for i in range(1, 4):
            send(dict(data, intensity=np.roll(data["intensity"], i, axis=1)))
            settle()
        assert count.paints == 0, (code, count.paints)
        assert before != _client(w)
        count.paints = 0
        # 同一次事件循环中既有纯纹理更新、又有不可省略的标注变化。
        send(data)
        if code == "B04":
            child.set_frame(dict(base, radar=data, traffic=None))
        else:
            send(dict(data, scan_id="latest"))
        settle()
        assert count.paints and view._painted_key == view._foreground_key()
        if code == "R01":
            view.set_cursor(0, 20)
            send(data)
            settle()
            old = view.gate_at(0, 20)
            changed = np.full_like(data["intensity"], 1 if old != 1 else 3)
            count.paints = 0
            send(dict(data, intensity=changed))
            settle()
            assert count.paints and view.gate_at(0, 20) != old
        send(data)
        settle()
        send(dict(data, intensity=np.roll(data["intensity"], 5, axis=1)))
        w.hide()
        assert not view._viewport._sync.pending and view._viewport._sync.window_ref is None
        w.resize(872, 510)
        send(dict(data, intensity=np.roll(data["intensity"], 9, axis=1)))
        w.show()
        assert QTest.qWaitForWindowExposed(w, 4000)
        settle()
        dispose(w)
        print("[通过]", code, "同窗连续扫描、合并输入的标注、隐藏恢复与调整尺寸")


def check_large(app):
    """核对同一交换链上先后绘制的回波、游标与标注，清空后切回独立前景。"""
    from unittest.mock import patch
    from tests.perf.instrument_load import Load
    from InstructionX_UIKit.components import MarineRadar
    from demo.instruments.scans import marine, weather

    screen = app.primaryScreen()
    ratio = screen.devicePixelRatio()
    width, height = max(1040, round(2120/ratio)), round(1150/ratio)
    if width > screen.size().width() or height > screen.size().height():
        print("[未验证] 当前屏幕无法放入大尺寸雷达")
        return
    for code, data in (("R01", weather()), ("R02", marine())):
        view = Load(code).view
        passive(view)
        # 锁定对照帧的焦点状态，另行核对大图层上的完整焦点框。
        view.setFocusPolicy(Qt.NoFocus)
        view.setWindowFlag(Qt.FramelessWindowHint)
        view.setWindowFlag(Qt.WindowStaysOnBottomHint)
        view.setScreen(screen)
        view.resize(width, height)
        try:
            view.show()
            assert QTest.qWaitForWindowExposed(view, 4000)
            view.set_echo_frame(data)
            view.set_cursor(12, 2.4)
            for i in (0, 1, 2):
                if i == 1:
                    if isinstance(view, MarineRadar):
                        view.set_echo_frame(dict(data, heading=359))
                    else:
                        view.set_slice("vertical", data)
                        view.set_config(projection="vertical")
                elif i == 2:
                    ThemeManager.instance().set_mode("light")
                view.update()
                QTest.qWait(140)
                assert view._foreground.isHidden() and view._viewport._state.uploaded is view._grid
                actual = pixels(_client(view))
                with patch.object(type(view), "_direct_marks", return_value=False):
                    view._invalidate()
                    QTest.qWait(125)
                    expected = pixels(_client(view))
                    assert not view._foreground.isHidden()
                rgb = lambda arr: arr.view(np.uint8).reshape(*arr.shape, 4)[:, :, :3].astype(np.int16)
                error = abs(rgb(actual)-rgb(expected)).max(2)
                assert error.mean() < 1.4 and (error>40).mean() < .01, (code, i, error.mean())
                view.update()
                QTest.qWait(125)
                assert np.array_equal(actual, pixels(_client(view)))
            check_focus_frame(view, lambda w: pixels(_client(w)))
            view.set_echo_frame(None)
            QTest.qWait(125)
            assert not view._foreground.isHidden() and view._viewport._state.uploaded is None
            view.set_echo_frame(data)
            QTest.qWait(125)
            assert view._foreground.isHidden()
            view.resize(800, 492)
            QTest.qWait(125)
            assert not view._foreground.isHidden()
            ThemeManager.instance().set_mode("dark")
        finally:
            dispose(view)
        print("[通过]", code, "大窗口标注与独立前景对照、清空、缩放和转向")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        ThemeManager.instance().apply(app)
        check_projection(app)
        check_integration(app)
        check_navigation(app)
        check_latest(app)
        check_turning(app)
        check_target_motion(app)
        check_large(app)
