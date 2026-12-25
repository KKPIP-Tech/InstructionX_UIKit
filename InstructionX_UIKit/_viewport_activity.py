# -*- coding: utf-8 -*-
"""按顶层窗口状态暂停和恢复 QWidget 视口及组件动画。"""

import weakref

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from shiboken6 import isValid


class ViewportActivity(QObject):
    """顶层窗口最小化时子控件仍可能是可见的，不能单靠显隐事件判断。"""

    def __init__(self, viewport):
        super().__init__(viewport)
        self._window_ref = None
        self._resume = QTimer(self)
        self._resume.setSingleShot(True)
        self._resume.timeout.connect(self._restore)

    def attach(self):
        viewport = self.parent()
        window = viewport.window()
        previous = self._window_ref() if self._window_ref is not None else None
        if previous is not window:
            self.detach()
            self._window_ref = weakref.ref(window)
            window.installEventFilter(self)
        if window.isMinimized():
            self._resume.stop()
            viewport._suspend()
            return False
        return True

    def detach(self):
        self._resume.stop()
        window = self._window_ref() if self._window_ref is not None else None
        if window is not None and isValid(window):
            window.removeEventFilter(self)
        self._window_ref = None

    def _restore(self):
        viewport = self.parent()
        if viewport.isVisible() and not viewport.window().isMinimized():
            viewport._restore()

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() != QEvent.WindowStateChange:
            return False
        # Python 循环回收可能先于 Qt 卸下过滤器。此时不能再向宿主分派事件。
        window_ref = getattr(self, "_window_ref", None)
        resume = getattr(self, "_resume", None)
        if window_ref is None or obj is not window_ref() or resume is None or not isValid(resume):
            return False
        if obj.isMinimized():
            resume.stop()
            self.parent()._suspend()
        elif event.oldState() & Qt.WindowMinimized:
            # 还原时 Qt 未必会再次派发 showEvent，等当前状态分发完再同步。
            resume.start(0)
        return False


class RasterActivityMixin:
    """让软件回退与直接画布遵循相同的窗口生命周期。"""

    _paint_on_grab = True

    def _init_activity(self, owner):
        self._activity_owner = owner
        self._activity = ViewportActivity(self)

    def _suspend(self):
        self._activity_owner.on_ui_deactivated()

    def _restore(self):
        if not self._activity_owner._ui_active:
            self._activity_owner.on_ui_activated()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):  # noqa: N802
        # 顶层控件被循环回收时，Qt 仍会给已清空 Python 属性的子视口发送隐藏事件。
        activity = getattr(self, "_activity", None)
        if not event.spontaneous() and activity is not None and isValid(activity):
            activity.detach()
        super().hideEvent(event)
