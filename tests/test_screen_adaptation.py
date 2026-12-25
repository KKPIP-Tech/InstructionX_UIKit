# -*- coding: utf-8 -*-
"""顶层窗口缩放与工作区变动、布局优先级和监听清理。"""

import gc
import os
from pathlib import Path
import sys
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from unittest.mock import patch

from PySide6.QtCore import QEvent, QRect, QSize
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QMainWindow
from shiboken6 import isValid

from InstructionX_UIKit import AutoHideDockWidget, FloatingPanel, set_screen_adaptation
from InstructionX_UIKit._screen import window_screen
from InstructionX_UIKit.desktop.screen_adaptation import _ScreenAdaptation, _increment_base
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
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
    wait_for_scene(lambda: window.windowHandle().isExposed() and not guard._timer.isActive(),
                   "首次显示并完成屏幕适配")
    assert len(guard._bindings) == 2
    normal = window.size()
    if app.platformName() in ("offscreen", "minimal", "minimalegl"):
        assert normal == QSize(516, 316), normal
    screen = window_screen(window)
    native = screen.availableGeometry()
    smaller = QRect(native.topLeft(), QSize(420, 320))

    def change():
        settled = QSignalSpy(guard._timer.timeout)
        for _ in range(5):
            app.sendEvent(window, QEvent(QEvent.DevicePixelRatioChange))
        assert guard._timer.isActive()
        # 有移动事件时适配会重新计时，必须等本次请求实际执行并停止。
        wait_for_scene(lambda: settled.count() and not guard._timer.isActive(),
                       "合并跨屏更新并完成窗口尺寸校正")
        assert settled.count() == 1, settled.count()

    with patch.object(screen, "availableGeometry", return_value=smaller):
        change()
        assert smaller.contains(window.frameGeometry()), (smaller, window.frameGeometry())
        assert guard._preferred == normal and window.size() != normal
        window.hide()
        assert not guard._bindings
        window.show()
        wait_for_scene(lambda: window.windowHandle().isExposed() and not guard._timer.isActive(),
                       "恢复显示并重新绑定屏幕")
        assert len(guard._bindings) == 2
        assert guard._preferred == normal
    # 高缩放下虚拟屏可能比初始画布还小，明确模拟移入更大的工作区。
    larger = QRect(native.topLeft(), native.size().expandedTo(QSize(800, 600)))
    with patch.object(screen, "availableGeometry", return_value=larger):
        change()
        assert window.size() == normal, (window.size(), normal)
        assert larger.contains(window.frameGeometry()), window.frameGeometry()
    for i in range(5):
        guard._screen_changed(screen)
        assert len(guard._bindings) == 2
    window.resize(380, 288)
    change()
    assert window.size() == QSize(380, 288)
    guard._schedule()
    if isinstance(window, FloatingPanel):
        with patch.object(screen, "availableGeometry", return_value=larger):
            target = (larger.x() + 88, larger.y() + 114, 356, 234)
            assert window.restore_geometry(target, screen=screen)
            assert not guard._timer.isActive()
            QTest.qWait(100)
            assert window.geometry_state() == target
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


def check_increment():
    """X11 的默认尺寸步长不能在每次恢复时扣掉一个像素。"""
    for ratio in (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.5):
        step = (QSize(1, 1) * ratio).width()
        for width in range(390, 550):
            size = QSize(width, width + 13)
            base = _increment_base(size, ratio)
            if ratio.is_integer() or step == 1:
                assert not base.isValid()
            else:
                assert base.isValid()
                delta = (size * ratio) - (base * ratio)
                assert delta.width() % step == delta.height() % step == 0

    for custom in (False, True):
        window = QMainWindow()
        passive(window)
        if custom:
            window.setSizeIncrement(8, 12)
            window.setBaseSize(16, 24)
        window.resize(416, 300)
        window.show()
        QTest.qWait(90)
        handle = window.windowHandle()
        original = (handle.sizeIncrement(), handle.baseSize())
        set_screen_adaptation(window)
        guard = window._uik_screen_adaptation
        guard.align_size(QSize(418, 304))
        if custom:
            assert (handle.sizeIncrement(), handle.baseSize()) == original
        set_screen_adaptation(window, False)
        assert (handle.sizeIncrement(), handle.baseSize()) == original
        dispose(window)
    print("[通过] 分数缩放窗口步长、宿主自定义约束及停用后的恢复")


def check_shared_screens(app):
    """带事件过滤器的窗口被回收，别的窗口仍须能使用同一块屏幕。"""
    from demo.window_host import WindowHost
    from InstructionX_UIKit.components import Dialog, ProgressBar
    from InstructionX_UIKit.theme import ThemeManager
    from InstructionX_UIKit.tokens import TokenState

    screens = app.screens()
    for _ in range(8):
        window = WindowHost()
        passive(window)
        window.show()
        app.processEvents()
        assert window_screen(window) in screens
        reference = weakref.ref(window)
        window.close()
        del window
        gc.collect()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert reference() is None
        assert all(isValid(screen) for screen in screens)
        assert app.screens() == screens
        dialog = Dialog(title="回收后再次打开")
        passive(dialog)
        progress = ProgressBar(parent=dialog)
        dialog.show()
        app.processEvents()
        ThemeManager.instance().toggle()
        TokenState.instance().token_changed.emit("color.text.primary")
        dialog.close()
        refs = weakref.ref(dialog), weakref.ref(progress)
        del progress, dialog
        gc.collect()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert all(ref() is None for ref in refs)
        assert all(isValid(screen) for screen in screens)
    print("[通过] 关闭与回收窗口后，应用共享的屏幕仍然有效")


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with checked_callbacks():
        check_shared_screens(app)
        check_increment()
        for window in (QMainWindow(), FloatingPanel("独立面板"), AutoHideDockWidget("目录")):
            check_window(app, window)


if __name__ == "__main__":
    main()
