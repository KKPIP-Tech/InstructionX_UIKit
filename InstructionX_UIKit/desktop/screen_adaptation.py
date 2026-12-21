# -*- coding: utf-8 -*-
"""在桌面换屏或工作区改变后保持窗口的逻辑尺寸。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtWidgets import QStyle, QWidget
from shiboken6 import isValid

from ._window_geometry import _fit_client

__all__ = ["set_screen_adaptation"]


def _normal(window):
    return not (window.isMinimized() or window.isMaximized() or window.isFullScreen())


class _ScreenAdaptation(QObject):
    """由窗口持有。只在显示器条件变化时安排一次校正，移动中不抢占系统拖动。"""

    def __init__(self, window):
        super().__init__(window)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._settle)
        self._bindings = []
        self._preferred = QSize()
        self._fitted = QSize()
        self._applying = False
        window.installEventFilter(self)
        if window.isVisible() and window.isWindow():
            self._attach()

    def _disconnect(self):
        for owner, connection in self._bindings:
            if isValid(owner):
                QObject.disconnect(connection)
        self._bindings.clear()

    def _attach(self):
        window = self.parent()
        handle = window.windowHandle()
        self._disconnect()
        if handle is None or not window.isWindow():
            return
        if _normal(window) and self._fitted != window.size():
            self._preferred = window.size()
        self._bindings.append((handle, handle.screenChanged.connect(self._screen_changed)))
        self._screen_changed(handle.screen())

    def _screen_changed(self, screen):
        if len(self._bindings) > 1:
            previous, connection = self._bindings.pop()
            if isValid(previous):
                QObject.disconnect(connection)
        if screen is not None:
            self._bindings.append((screen, screen.availableGeometryChanged.connect(self._schedule)))
            self._schedule()

    def _schedule(self):
        window = self.parent()
        if window.isWindow() and window.isVisible() and _normal(window) and not self._applying:
            # Qt 可能先发换屏信号，再分批更新原生边框。等待两个刷新周期，
            # 不跟随系统边框的中间尺寸来回排版。
            screen = window.screen()
            hz = screen.refreshRate() if screen is not None else 0
            self._timer.start(round(2000 / max(30, min(240, hz))))

    def _resized(self, window, event):
        size = window.size()
        if size == self._fitted or not _normal(window):
            return
        if self._timer.isActive() and event.spontaneous() and self._preferred.isValid():
            # 换屏期间只消除系统标题栏和边框取整带来的小幅偏差。
            # 整窗贴靠、用户调整大小及窗口管理器的平铺布局优先。
            baseline = self._preferred if self._fitted.isEmpty() else self._fitted
            delta = size - baseline
            border = max(window.frameSize().height() - size.height(),
                         window.style().pixelMetric(QStyle.PM_TitleBarHeight, None, window))
            if max(abs(delta.width()), abs(delta.height())) <= border:
                return
        self._preferred = size
        self._fitted = QSize()

    def reset(self):
        """宿主显式恢复布局优先，取消先前屏幕尚未处理的尺寸请求。"""
        self._timer.stop()
        self._preferred = self.parent().size()
        self._fitted = QSize()

    def detach(self):
        self._timer.stop()
        self._disconnect()
        self.parent().removeEventFilter(self)
        self.deleteLater()

    def eventFilter(self, window, event):  # noqa: N802
        if self._applying:
            return False
        kind = event.type()
        if kind == QEvent.Hide:
            self._timer.stop()
            self._disconnect()
        elif kind in (QEvent.Show, QEvent.WindowStateChange, QEvent.DevicePixelRatioChange,
                       QEvent.Move, QEvent.Resize) and window.isWindow():
            if kind == QEvent.Show:
                self._attach()
            elif kind == QEvent.WindowStateChange:
                self._timer.stop()
                self._schedule()
            elif kind == QEvent.DevicePixelRatioChange:
                self._schedule()
            elif kind == QEvent.Move and self._timer.isActive():
                # 只延后本次换屏，允许用户把窗口停在横跨两屏的位置。
                self._timer.start()
            elif kind == QEvent.Resize:
                self._resized(window, event)
        return False

    def _settle(self):
        window = self.parent()
        if (not window.isWindow() or not window.isVisible() or window.screen() is None
                or not _normal(window)):
            return
        current = window.geometry()
        requested = current.size() if self._preferred.isEmpty() else self._preferred
        rect = _fit_client(window, (*current.topLeft().toTuple(), *requested.toTuple()),
                           window.screen(), frame=False)
        # 仅在需要适应可用区或标题栏不可达时调整位置，普通跨屏保留拖动落点。
        if rect.size() == requested and self._fitted.isEmpty():
            frame = window.frameGeometry()
            area = window.screen().availableGeometry()
            if area.intersects(frame) and area.top() <= frame.top() <= area.bottom():
                rect.moveTopLeft(current.topLeft())
        self._fitted = rect.size() if rect.size() != requested else QSize()
        if current != rect:
            self._applying = True
            try:
                if current.topLeft() == rect.topLeft():
                    window.resize(rect.size())
                else:
                    window.setGeometry(rect)
            finally:
                self._applying = False


def set_screen_adaptation(window: QWidget, enabled: bool = True) -> None:
    """为一个宿主窗口启停跨屏尺寸校正。保留系统拖动、窗口状态和显式布局。"""
    if not isinstance(window, QWidget):
        raise TypeError("window 必须是 QWidget")
    guard = getattr(window, "_uik_screen_adaptation", None)
    if enabled and guard is None:
        window._uik_screen_adaptation = _ScreenAdaptation(window)
    elif not enabled and guard is not None:
        guard.detach()
        window._uik_screen_adaptation = None
