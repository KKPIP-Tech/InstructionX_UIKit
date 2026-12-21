# -*- coding: utf-8 -*-
"""从应用查询屏幕，避免将共享的 QScreen 包装对象绑定到某个窗口的生存期。"""

from PySide6.QtCore import QPoint
from PySide6.QtGui import QGuiApplication, QScreen, QWindow


def window_screen(window) -> QScreen | None:
    """优先用窗口中心所在屏幕；跨越空隙时按相交区域和设备比例选择。"""
    # PySide6 部分版本会把 QWidget.screen() / QWindow.screen() 返回的
    # 包装对象挂到窗口下。关闭一个窗口后，别的窗口仍需使用同一屏幕。
    handle = window if isinstance(window, QWindow) else window.window().windowHandle()
    if handle is None:
        center = window.window().frameGeometry().center()
        return QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
    center = QPoint(handle.width() // 2, handle.height() // 2)
    screen = QGuiApplication.screenAt(handle.mapToGlobal(center))
    dpr = handle.devicePixelRatio()
    if screen is not None and screen.devicePixelRatio() == dpr:
        return screen
    rect = handle.geometry()
    best, area = None, 0
    for candidate in QGuiApplication.screens():
        if candidate.devicePixelRatio() != dpr:
            continue
        overlap = candidate.geometry().intersected(rect)
        if overlap.width() * overlap.height() > area:
            best, area = candidate, overlap.width() * overlap.height()
    return best or screen or QGuiApplication.primaryScreen()
