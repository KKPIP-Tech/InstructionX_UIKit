# -*- coding: utf-8 -*-
"""真实窗口测试的异常传递、前台验证和客户区截图。"""

from contextlib import contextmanager
from pathlib import Path
import sys
import time

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtGui import QGuiApplication, QImage


@contextmanager
def checked_callbacks():
    """把 PySide6 在事件循环中交给 excepthook 的异常转为脚本失败。"""
    previous = sys.excepthook
    failures = []

    def fail(kind, value, traceback):
        previous(kind, value, traceback)
        if not failures:
            failures.append(str(value))
            app = QCoreApplication.instance()
            if app is not None:
                QTimer.singleShot(0, app, app.quit)

    sys.excepthook = fail
    try:
        yield
    finally:
        sys.excepthook = previous
        if failures and sys.exc_info()[0] is None:
            raise AssertionError(f"Qt 回调异常，验收失败：{failures[0]}")


def grab_canvas(viewport, timeout_ms=6000):
    """取一次异步回读，不留下可中止下一次测试的应用退出计时器。"""
    from PySide6.QtTest import QTest

    frames = []
    deadline = time.monotonic() + timeout_ms / 1000
    viewport.grab_canvas(lambda image: frames.append(image.copy()))
    while not frames and time.monotonic() < deadline:
        QTest.qWait(2)
    if not frames or frames[0].isNull():
        raise AssertionError(f"{type(viewport).__name__} 未返回有效画面")
    return frames[0].convertToFormat(QImage.Format_RGBA8888)


def activate_window(widget):
    """只请求 Qt 激活并验证前台，无需移动或点击系统指针。"""
    from PySide6.QtTest import QTest
    window = widget.window()
    window.raise_()
    window.activateWindow()
    if not QTest.qWaitForWindowActive(window, 2000) or not window.windowHandle().isExposed():
        return False
    if sys.platform == "win32":
        from tests.perf.native_input import is_foreground
        return is_foreground(window)
    return True


def save_window(widget, name):
    """截图失败时中止验收，拒绝用控件离屏绘制替代系统截图。"""
    window = widget.window()
    if sys.platform == "win32":
        from tests.perf.native_screen import grab_native_window
        image = grab_native_window(window)
    else:
        screen = window.screen() or QGuiApplication.primaryScreen()
        image = screen.grabWindow(window.winId()).toImage()
    target = Path(__file__).resolve().parents[1] / "shots" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if image.isNull() or not image.save(str(target)):
        raise AssertionError(f"无法取得窗口截图：{target}")
    return target
