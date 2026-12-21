# -*- coding: utf-8 -*-
"""真实窗口回归：顺序点击聊天/图表/蓝图时顶层窗口不得销毁重建。"""

import os
import sys
from pathlib import Path

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal"):
    print("[跳过] 顶层表面重建检查需要真实桌面")
    sys.exit(0)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import ctypes  # noqa: E402
import ctypes.wintypes as wt  # noqa: E402
from tests.perf.qt_window_check import checked_callbacks, save_window  # noqa: E402
from tests.perf.qt_workspace import passive  # noqa: E402
from PySide6.QtCore import QEvent, QObject, Qt, QTimer, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QPlatformSurfaceEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from main import MainWindow  # noqa: E402


class SurfaceMonitor(QObject):
    """观察被测顶层窗口的 Qt 平台表面，关闭测试窗口前停止记录。"""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.handle = window.windowHandle()
        self.initial_id = int(window.winId())
        self.phase = "启动"
        self.destroyed_at = []
        self.handle.installEventFilter(self)

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.PlatformSurface
                and event.surfaceEventType() == QPlatformSurfaceEvent.SurfaceAboutToBeDestroyed):
            self.destroyed_at.append(self.phase)
        return False

    def check_handle(self):
        assert self.window.windowHandle() is self.handle, f"{self.phase} 替换了顶层 QWindow"
        assert int(self.window.winId()) == self.initial_id, f"{self.phase} 替换了原生窗口"


def monitor_windows(monitor):
    """同时核对本测试线程的原生窗口销毁通知，以句柄判断，避免依赖标题或截短指针。"""
    if sys.platform != "win32":
        return lambda: None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    hook_proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.CallNextHookEx.argtypes = [
        ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
    user32.SetWindowsHookExW.restype = ctypes.c_void_p
    user32.SetWindowsHookExW.argtypes = [
        ctypes.c_int, hook_proc, ctypes.c_void_p, wt.DWORD]
    user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]

    @hook_proc
    def callback(code, wparam, lparam):
        if code == 4 and wparam == monitor.initial_id:
            monitor.destroyed_at.append(monitor.phase)
        return user32.CallNextHookEx(None, code, wparam, lparam)

    hook = user32.SetWindowsHookExW(5, callback, None, kernel32.GetCurrentThreadId())
    if not hook:
        raise ctypes.WinError(ctypes.get_last_error())

    def remove():
        nonlocal hook
        if hook:
            if not user32.UnhookWindowsHookEx(hook):
                raise ctypes.WinError(ctypes.get_last_error())
            hook = None
        # 回调的生存期必须覆盖安装至卸载的全过程。
        return callback

    return remove


def main():
    warnings = []
    phase = "startup"

    def on_message(_mode, _context, message):
        if "QWidget::mapFrom" in message:
            warnings.append(message)
            print(f"[Qt][{phase}] {message}", flush=True)

    app = QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    window = MainWindow()
    passive(window)
    previous = qInstallMessageHandler(on_message)
    window.show()
    monitor = SurfaceMonitor(window)
    remove = monitor_windows(monitor)

    keys = ["chat_conversation", "tokens", "chat_conversation", "charts", "tokens",
            "charts", "blueprint", "tokens", "blueprint"]
    state = {"index": 0}

    def advance():
        nonlocal phase
        monitor.check_handle()
        assert monitor.handle.isExposed(), "主窗口未显示"
        if state["index"] >= len(keys):
            save_window(window, "page_switch_real.png", client_only=True)
            monitor.check_handle()
            print(f"[验收] 主窗口销毁阶段={monitor.destroyed_at} "
                  f"导航和坐标异常={warnings}", flush=True)
            monitor.handle.removeEventFilter(monitor)
            remove()
            state["finished"] = True
            app.exit(1 if monitor.destroyed_at or warnings else 0)
            return
        key = keys[state["index"]]
        state["index"] += 1
        monitor.phase = phase = key
        window._sidebar.reveal(key)
        item = window._sidebar._items[key]
        assert item.isVisible()
        window._sidebar.findChild(QScrollArea).ensureWidgetVisible(item)
        app.processEvents()
        QTest.mouseClick(item, Qt.LeftButton)
        print(f"[顺序导航] {state['index']}/{len(keys)} {key} "
              f"current={window._current}", flush=True)
        if window._current != key:
            warnings.append(f"导航失败: {key}")
        QTimer.singleShot(1800, window, advance)

    QTimer.singleShot(500, window, advance)
    try:
        return app.exec() or int(not state.get("finished"))
    finally:
        remove()
        qInstallMessageHandler(previous)
        window.close()


if __name__ == "__main__":
    with checked_callbacks():
        code = main()
    sys.exit(code)
