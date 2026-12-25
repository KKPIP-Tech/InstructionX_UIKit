# -*- coding: utf-8 -*-
"""系统窗口手势与手动回退回归（直接运行，不使用 pytest）。"""

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.window_host import WindowHost
from InstructionX_UIKit.components import Dialog
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import wait_for_scene
from tests.perf.qt_workspace import dispose, passive, send_mouse

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def check(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


def make_host():
    host = WindowHost()
    host.show()
    assert QTest.qWaitForWindowExposed(host, 3000)
    wait_for_scene(lambda: host.geometry() == host.windowHandle().geometry(),
                   "窗口管理器确定无边框窗口的位置与大小")
    return host


@check("系统 move 成功时不走手动位移")
def _():
    host = make_host()
    calls = []
    host.gesture._system_move = lambda handle: calls.append(handle) or True
    geometry = host.geometry()
    QTest.mouseClick(host._titlebar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(50, 24))
    assert len(calls) == 1
    QTest.mouseMove(host, QPoint(90, 70))
    assert host.geometry() == geometry
    host.close()


@check("系统 resize 四角映射成功")
def _():
    host = make_host()
    calls = []
    host.gesture._system_resize = lambda handle, edges: calls.append(edges) or True
    geometry = host.geometry()
    QTest.mouseClick(host._titlebar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     host._titlebar.rect().bottomRight() - QPoint(1, 1))
    assert len(calls) == 1
    assert calls[0] == (Qt.RightEdge | Qt.BottomEdge), calls
    QTest.mouseMove(host, QPoint(920, 70))
    assert host.geometry() == geometry
    host.close()


@check("系统不可用时手动移动窗口")
def _():
    host = make_host()
    host.gesture._system_move = lambda handle: False
    origin = host.geometry()
    QTest.mousePress(host._titlebar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(50, 24))
    manual_origin = host.gesture._manual[1]
    target_local = QPoint(50, 50)
    target_global = host.mapToGlobal(target_local)
    QTest.mouseMove(host, target_local)
    expected = origin.topLeft() + (target_global - manual_origin)
    wait_for_scene(lambda: host.geometry().topLeft() == expected, "窗口收到原生移动事件")
    assert host.geometry().size() == origin.size()
    QTest.mouseRelease(host._titlebar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(50, 50))
    host.close()


@check("对话框优先系统移动，手动回退保留锚点且失焦或释放时结束")
def _():
    from unittest.mock import patch

    dialog = Dialog(title="测试拖动")
    dialog.setWindowModality(Qt.NonModal)
    passive(dialog)
    dialog.resize(480, 260)
    dialog.show()
    QTest.qWait(60)
    bar = dialog._header
    handle = dialog.windowHandle()
    local = QPoint(40, bar.height() // 2)
    try:
        with patch.object(handle, "startSystemMove", return_value=True) as start:
            press = bar.mapToGlobal(local)
            origin = dialog.geometry()
            send_mouse(bar, QEvent.MouseButtonPress, press)
            start.assert_called_once_with()
            send_mouse(bar, QEvent.MouseMove, press + QPoint(36, 16))
            send_mouse(bar, QEvent.MouseButtonRelease, press)
            assert dialog.geometry() == origin and dialog._drag is None
        with patch.object(handle, "startSystemMove", return_value=False):
            for end in (QEvent.UngrabMouse, QEvent.WindowDeactivate, QEvent.MouseButtonRelease):
                press = bar.mapToGlobal(local)
                dest = press + QPoint(16, 12)
                send_mouse(bar, QEvent.MouseButtonPress, press)
                assert dialog._drag is not None
                send_mouse(bar, QEvent.MouseMove, dest)
                wait_for_scene(lambda: (bar.mapToGlobal(local) == dest
                                        and handle.geometry() == dialog.geometry()),
                               "对话框和原生窗口同时移动到标题栏的目标位置")
                assert dialog.size() == origin.size()
                if end == QEvent.MouseButtonRelease:
                    send_mouse(bar, end, dest)
                else:
                    app.sendEvent(bar, QEvent(end))
                assert dialog._drag is None
                send_mouse(bar, QEvent.MouseMove, press)
                app.processEvents()
                assert bar.mapToGlobal(local) == dest
    finally:
        dispose(dialog)


@check("手动右下角缩放保留最小尺寸")
def _():
    host = make_host()
    host.gesture._system_resize = lambda handle, edges: False
    origin = host.geometry()
    QTest.mousePress(host._titlebar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     host._titlebar.rect().bottomRight() - QPoint(1, 1))
    manual_origin = host.gesture._manual[1]
    target_local = QPoint(920, 70)
    target_global = host.mapToGlobal(target_local)
    QTest.mouseMove(host, target_local)
    delta = target_global - manual_origin
    assert host.width() == origin.width() + delta.x(), (
        host.width(), origin.width(), delta)
    assert host.height() == origin.height() + delta.y(), (
        host.height(), origin.height(), delta)
    QTest.mouseRelease(host._titlebar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(920, 70))
    host.close()


@check("客户区四边四角调用系统缩放")
def _():
    host = make_host()
    calls = []
    host.gesture._system_resize = lambda handle, edges: calls.append(edges) or True
    central = host.centralWidget()
    width, height = central.width(), central.height()
    cases = [
        (QPoint(2, height // 2), Qt.LeftEdge),
        (QPoint(width - 2, height // 2), Qt.RightEdge),
        (QPoint(width // 2, 2), Qt.TopEdge),
        (QPoint(width // 2, height - 2), Qt.BottomEdge),
        (QPoint(2, 2), Qt.LeftEdge | Qt.TopEdge),
        (QPoint(width - 2, 2), Qt.RightEdge | Qt.TopEdge),
        (QPoint(2, height - 2), Qt.LeftEdge | Qt.BottomEdge),
        (QPoint(width - 2, height - 2), Qt.RightEdge | Qt.BottomEdge),
    ]
    for point, expected in cases:
        QTest.mouseClick(central, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, point)
        assert calls and calls[-1] == expected, (point, expected, calls)
    host.close()


@check("标题栏双击最大化与还原")
def _():
    host = make_host()
    origin = host.geometry()
    QTest.mouseDClick(host._titlebar, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier, QPoint(50, 24))
    assert host.isMaximized(), host.windowState()
    QTest.mouseDClick(host._titlebar, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier, QPoint(50, 24))
    assert not host.isMaximized(), host.windowState()
    assert host.geometry() == origin, (host.geometry(), origin)
    assert host.gesture._manual is None
    host.close()


@check("透明宿主与关闭按钮正常")
def _():
    host = make_host()
    assert host.testAttribute(Qt.WA_TranslucentBackground)
    assert host.testAttribute(Qt.WA_NoSystemBackground)
    assert not host.autoFillBackground()
    close = host._titlebar.findChild(__import__(
        "PySide6.QtWidgets", fromlist=["QToolButton"]).QToolButton)
    QTest.mouseClick(close, Qt.MouseButton.LeftButton)
    assert not host.isVisible()


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
