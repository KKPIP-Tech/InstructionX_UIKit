# -*- coding: utf-8 -*-
"""在桌面换屏或工作区改变后保持窗口的逻辑尺寸。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QStyle, QWidget
from shiboken6 import isValid

from .._screen import window_screen
from ._window_geometry import _fit_client

__all__ = ["set_screen_adaptation"]


def _normal(window):
    return not (window.isMinimized() or window.isMaximized() or window.isFullScreen())


def _increment_base(size, dpr):
    """让 X11 默认原生步长经过请求尺寸，基准只需匹配各轴余数。"""
    step = (QSize(1, 1) * dpr).width()
    if step <= 1 or dpr.is_integer():
        return QSize()
    pixels = size * dpr
    # 常见分数缩放下 1 至 8 个逻辑像素即可覆盖所有余数。
    # 非标准比例找不到小基准时仍交由窗口管理器处理。
    values = {}
    for span in range(1, 33):
        values.setdefault((QSize(span, span) * dpr).width() % step, span)
        if len(values) == step:
            break
    width = values.get(pixels.width() % step)
    height = values.get(pixels.height() % step)
    return QSize(width, height) if width and height else QSize()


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
        self._xcb = QGuiApplication.platformName() == "xcb"
        self._hint = None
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
        self.align_size(window.size())
        self._bindings.append((handle, handle.screenChanged.connect(self._screen_changed)))
        # 无头平台的虚拟屏幕通常只有 800×800。首次显示保留调用方指定的
        # 画布尺寸，仍监听后续显式的显示器和可用区变动。
        desktop = QGuiApplication.platformName() not in ("offscreen", "minimal", "minimalegl")
        self._screen_changed(window_screen(handle), fit=desktop)

    def align_size(self, size):
        """只调整 XCB 的默认步长基准，不改宿主设置的网格或最小尺寸。"""
        if not self._xcb:
            return
        window = self.parent()
        handle = window.windowHandle()
        if handle is None:
            return
        # QWidget 的尺寸约束不一定同步到原生句柄，两个层级均需尊重。
        if (not window.baseSize().isNull() or not window.sizeIncrement().isNull()
                or not handle.sizeIncrement().isEmpty()):
            self._restore_hint(handle)
            return
        base = _increment_base(size, handle.devicePixelRatio())
        if (self._hint and self._hint[0] is handle and self._hint[2] == base
                and handle.baseSize() == base):
            return
        self._restore_hint(handle)
        if handle.baseSize().isValid() and not handle.baseSize().isNull():
            return
        if base.isValid():
            self._hint = (handle, handle.baseSize(), base)
            handle.setBaseSize(base)

    def _restore_hint(self, handle):
        if self._hint is not None:
            previous, original, applied = self._hint
            self._hint = None
            if previous is handle and handle.baseSize() == applied:
                handle.setBaseSize(original)

    def _screen_changed(self, screen, *, fit=True):
        if len(self._bindings) > 1:
            previous, connection = self._bindings.pop()
            if isValid(previous):
                QObject.disconnect(connection)
        if screen is not None:
            self._bindings.append((screen, screen.availableGeometryChanged.connect(self._schedule)))
            if fit:
                self._schedule()

    def _schedule(self):
        window = self.parent()
        if window.isWindow() and window.isVisible() and _normal(window) and not self._applying:
            # Qt 可能先发换屏信号，再分批更新原生边框。等待两个刷新周期，
            # 不跟随系统边框的中间尺寸来回排版。
            screen = window_screen(window)
            hz = screen.refreshRate() if screen is not None else 0
            self._timer.start(round(2000 / max(30, min(240, hz))))

    def _resized(self, window, event):
        size = window.size()
        if not event.spontaneous():
            self.align_size(size)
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
        self._restore_hint(self.parent().windowHandle())
        self.parent().removeEventFilter(self)
        self.deleteLater()

    def eventFilter(self, window, event):  # noqa: N802
        # 带事件过滤器的窗口被循环回收时，Qt 仍可能在 Python 属性清空
        # 之后发送最后的隐藏与销毁事件。此时交由父子对象自动释放。
        if getattr(self, "_applying", True) or not isValid(self):
            return False
        kind = event.type()
        if kind == QEvent.Hide:
            self._timer.stop()
            self._disconnect()
            self._restore_hint(window.windowHandle())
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
        if not window.isWindow() or not window.isVisible() or not _normal(window):
            return
        screen = window_screen(window)
        if screen is None:
            return
        current = window.geometry()
        requested = current.size() if self._preferred.isEmpty() else self._preferred
        rect = _fit_client(window, (*current.topLeft().toTuple(), *requested.toTuple()),
                           screen, frame=False)
        # 仅在需要适应可用区或标题栏不可达时调整位置，普通跨屏保留拖动落点。
        if rect.size() == requested and self._fitted.isEmpty():
            frame = window.frameGeometry()
            area = screen.availableGeometry()
            if area.intersects(frame) and area.top() <= frame.top() <= area.bottom():
                rect.moveTopLeft(current.topLeft())
        self._fitted = rect.size() if rect.size() != requested else QSize()
        self.align_size(rect.size())
        self._applying = True
        try:
            if current.topLeft() != rect.topLeft():
                window.setGeometry(rect)
            elif current.size() != rect.size():
                window.resize(rect.size())
            # 跨屏的原生移动可能只更新 QWidget 的 DPR，句柄仍沿用原来的
            # 物理像素。等窗口稳定后同步，否则下次移动会再次改变逻辑尺寸。
            handle = window.windowHandle()
            if (handle is not None and window.size() == rect.size()
                    and handle.size() != rect.size() and QGuiApplication.platformName() == "windows"):
                handle.resize(rect.size())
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
