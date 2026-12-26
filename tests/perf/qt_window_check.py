# -*- coding: utf-8 -*-
"""真实窗口测试的异常传递、前台验证和客户区截图。"""

from contextlib import contextmanager
import gc
from pathlib import Path
import sys
import time

from PySide6.QtCore import QCoreApplication, QThread, QThreadPool, QTimer
from PySide6.QtGui import QGuiApplication, QImage


@contextmanager
def gui_thread_gc():
    """遍历 Demo 时只在界面线程显式回收循环引用，退出前等待样本读取结束。"""
    if not QThread.isMainThread():
        raise RuntimeError("逐页测试必须在界面线程执行")
    # 默认回收可能由任一分配 Python 对象的线程触发，包括解析 XML、CSV 的线程。
    # 页面遍历在截图之间调用 gc.collect()，避免后台线程销毁 Qt 包装对象。
    enabled = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        try:
            if not QThreadPool.globalInstance().waitForDone(10000):
                raise AssertionError("关闭页面后后台读取任务未退出")
            gc.collect()
        finally:
            if enabled:
                gc.enable()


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


def wait_for_scene(ready, description, timeout_ms=3000):
    """在有界时间内处理窗口事件，按实际场景状态判断是否可以开始功能断言。"""
    from PySide6.QtTest import QTest

    deadline = time.monotonic() + timeout_ms / 1000
    while not ready():
        if time.monotonic() >= deadline:
            raise AssertionError(f"等待{description}超过 {timeout_ms} 毫秒")
        QTest.qWait(5)


def wait_for_worker(ready, description, timeout_ms=8000):
    """处理排队的 Qt 信号，并主动释放 GIL 给运行 Python 的后台线程。"""
    deadline = time.monotonic() + timeout_ms / 1000
    while not ready():
        if time.monotonic() >= deadline:
            raise AssertionError(f"等待{description}超过 {timeout_ms} 毫秒")
        time.sleep(0.005)
        QCoreApplication.processEvents()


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


def save_window(widget, name, *, client_only=False):
    """原生前台截图与无焦点客户区检查分开保存，不用控件离屏绘制替代。"""
    window = widget.window()
    if client_only:
        from tests.perf.native_screen import read_window_client
        assert window.windowHandle().isExposed(), "测试窗口尚未显示"
        image = read_window_client(window)
        name = Path(name).with_stem(Path(name).stem + "_client")
    elif sys.platform == "win32":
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
