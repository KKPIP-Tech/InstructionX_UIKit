# -*- coding: utf-8 -*-
"""原生窗口等待交换链就绪后再执行图表抓图断言。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from tests.perf.qt_window_check import wait_for_scene


def ready_image(view):
    """离屏保留隐藏控件用例，实窗验证真正的子视口回读。"""
    if QApplication.platformName() not in ("offscreen", "minimal"):
        host = view.window()
        if not host.isVisible():
            host.setAttribute(Qt.WA_ShowWithoutActivating)
            host.show()
        wait_for_scene(
            lambda: (host.windowHandle() and host.windowHandle().isExposed()
                     and view.isVisible() and not view._resize_preview.active),
            "图表视口就绪",
        )
    return view.grab()
