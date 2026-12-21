# -*- coding: utf-8 -*-
"""顶层窗口缩放与工作区变动、布局优先级和监听清理。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from unittest.mock import patch

from PySide6.QtCore import QEvent, QRect, QSize
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow
from shiboken6 import isValid

from InstructionX_UIKit import AutoHideDockWidget, FloatingPanel, set_screen_adaptation
from InstructionX_UIKit.desktop.screen_adaptation import _ScreenAdaptation
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


def check_window(app, window):
    passive(window)
    assert window.windowHandle() is None
    if isinstance(window, QMainWindow):
        set_screen_adaptation(window)
    guard = window._uik_screen_adaptation
    for _ in range(5):
        set_screen_adaptation(window)
    assert window.findChildren(_ScreenAdaptation) == [guard]
    assert window.windowHandle() is None
    window.setGeometry(72, 84, 516, 316)
    window.show()
    QTest.qWait(110)
    assert len(guard._bindings) == 2
    normal = window.size()
    screen = window.screen()
    native = screen.availableGeometry()
    smaller = QRect(native.topLeft(), QSize(420, 320))

    def change():
        for _ in range(5):
            app.sendEvent(window, QEvent(QEvent.DevicePixelRatioChange))
        assert guard._timer.isActive()
        QTest.qWait(100)
        assert not guard._timer.isActive()

    with patch.object(screen, "availableGeometry", return_value=smaller):
        change()
        assert smaller.contains(window.frameGeometry()), (smaller, window.frameGeometry())
        assert guard._preferred == normal and window.size() != normal
        window.hide()
        assert not guard._bindings
        window.show()
        QTest.qWait(100)
        assert guard._preferred == normal
    change()
    assert window.size() == normal, (window.size(), normal)
    for i in range(5):
        guard._screen_changed(screen)
        assert len(guard._bindings) == 2
    window.resize(380, 288)
    change()
    assert window.size() == QSize(380, 288)
    guard._schedule()
    if isinstance(window, FloatingPanel):
        assert window.restore_geometry((88, 114, 356, 234), screen=screen)
        assert not guard._timer.isActive()
        QTest.qWait(100)
        assert window.geometry_state() == (88, 114, 356, 234)
    guard._schedule()
    set_screen_adaptation(window, False)
    set_screen_adaptation(window, False)
    assert not guard._bindings and not guard._timer.isActive()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not isValid(guard)
    set_screen_adaptation(window)
    guard = window._uik_screen_adaptation
    assert len(guard._bindings) == 2
    name = type(window).__name__
    dispose(window)
    assert not isValid(guard)
    print(f"[通过] {name} 的跨屏尺寸、主动调整和连接清理")


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with checked_callbacks():
        for window in (QMainWindow(), FloatingPanel("独立面板"), AutoHideDockWidget("目录")):
            check_window(app, window)


if __name__ == "__main__":
    main()
