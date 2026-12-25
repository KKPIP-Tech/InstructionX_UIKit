# -*- coding: utf-8 -*-
"""按 Qt 的逻辑像素和系统边框恢复桌面窗口。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QMargins, QObject, QPoint, QRect
from PySide6.QtGui import QGuiApplication, QScreen
from PySide6.QtWidgets import QWidget

from .._screen import window_screen


def _fit_client(window: QWidget, geometry, screen: QScreen, frame: bool) -> QRect:
    """标题栏也须留在工作区内，过大的最小尺寸优先保证左上角可达。"""
    x, y, width, height = geometry
    handle = window.windowHandle()
    margins = handle.frameMargins() if handle is not None else QMargins()
    if frame:
        x += margins.left()
        y += margins.top()
        width -= margins.left() + margins.right()
        height -= margins.top() + margins.bottom()
    bounds = screen.availableGeometry().marginsRemoved(margins)
    width = max(window.minimumWidth(), min(width, bounds.width(), window.maximumWidth()))
    height = max(window.minimumHeight(), min(height, bounds.height(), window.maximumHeight()))
    x = max(bounds.left(), min(x, bounds.right() - width + 1))
    y = max(bounds.top(), min(y, bounds.bottom() - height + 1))
    return QRect(x, y, max(1, width), max(1, height))


def _apply(window: QWidget, geometry, screen: QScreen, frame: bool) -> None:
    requested = _fit_client(window, geometry, screen, frame)
    adaptation = getattr(window, "_uik_screen_adaptation", None)
    if adaptation is not None:
        adaptation.align_size(requested.size())
    window.setGeometry(requested)
    handle = window.windowHandle()
    if handle is None or not window.isWindow():
        return
    # 跨屏时 Qt 可能已切换到新 DPR，但 QWidget 仍返回旧边框计算的尺寸。
    # 同步校正底层窗口，避免稍后的原生事件回写偏差或定时器覆盖下一次移动。
    if window.isMinimized() or window.isMaximized() or window.isFullScreen():
        return
    # 跨屏并铺满工作区时会先后变更缩放和边框，最多各补偿一次。
    for _ in range(2):
        target = _fit_client(window, geometry, screen, frame)
        if window.geometry() != target:
            window.setGeometry(target)
        if handle.geometry() != target and window.geometry() == target:
            handle.setGeometry(target)
        if target == requested:
            break
        requested = target


class _FitOnShow(QObject):
    """首次显示才有真实的系统边框，每个窗口最多保留一次待校正请求。"""

    frame_request = None
    system_position = None

    def eventFilter(self, window, event):
        if (self.frame_request is not None and event.type() == QEvent.Move
                and event.spontaneous() and event.oldPos() == self.frame_request.topLeft()):
            # 系统创建原生窗口时可能先把标题栏移回工作区。
            self.system_position = event.pos()
        elif event.type() == QEvent.Show:
            window.removeEventFilter(self)
            window._uik_fit_on_show = None
            self.deleteLater()
            screen = window_screen(window) if window.isWindow() else None
            if screen is not None:
                current = window.geometry()
                # 首次显示前宿主也可以自行重设几何，这时只校正当前边界。
                frame = (self.frame_request is not None
                         and current.size() == self.frame_request.size()
                         and current.topLeft() in (self.frame_request.topLeft(), self.system_position))
                rect = self.frame_request if frame else current
                _apply(window, rect.getRect(), screen, frame)
        return False


def restore_client_geometry(window: QWidget, geometry, screen: QScreen | None = None) -> None:
    """以客户区坐标和尺寸恢复浮窗，不为尚未显示的窗口强制创建原生句柄。"""
    restore_geometry(window, geometry, screen, frame=False)


def restore_geometry(window: QWidget, geometry, screen: QScreen | None, *, frame: bool) -> None:
    """工作区窗口快照包含系统边框，Dock 和独立浮窗快照仅记录客户区。"""
    if screen is None and all(-2**31 <= coordinate < 2**31 for coordinate in geometry[:2]):
        screen = QGuiApplication.screenAt(QPoint(*geometry[:2]))
    screen = screen or QGuiApplication.primaryScreen()
    if screen is None:
        window.setGeometry(*geometry)
        return
    guard = getattr(window, "_uik_fit_on_show", None)
    if window.windowHandle() is None and window.isWindow():
        window.setScreen(screen)
        if guard is None:
            guard = _FitOnShow(window)
            window._uik_fit_on_show = guard
            window.installEventFilter(guard)
    _apply(window, geometry, screen, frame)
    adaptation = getattr(window, "_uik_screen_adaptation", None)
    if adaptation is not None:
        adaptation.reset()
    if guard is not None:
        guard.frame_request = window.geometry() if frame and window.windowHandle() is None else None
        guard.system_position = None
