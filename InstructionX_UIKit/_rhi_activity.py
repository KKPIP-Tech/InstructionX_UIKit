# -*- coding: utf-8 -*-
"""合并同窗不透明 QRhiWidget 的更新，不将所有视口并入普通控件背板的脏区。"""

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QPaintEvent
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from ._viewport_activity import ViewportActivity


class RhiActivity(ViewportActivity):
    """尺寸稳定时，在同窗合成前更新已有的 RHI 纹理。"""

    def __init__(self, viewport):
        super().__init__(viewport)
        self._dispatching = False
        self.invalidate()

    def invalidate(self):
        self._pending = False
        self._request_size = None
        self._target = None
        self._submitted = False

    def painted(self, view):
        self._pending = False
        self._request_size = None
        self._target = (view.size(), view.devicePixelRatioF())
        self._submitted = False

    def submitted(self):
        self._submitted = self._target is not None

    def _initialized(self, view):
        return view is not None and isValid(view) and getattr(view, '_composition', None) is self

    def _active(self, view):
        return self._initialized(view) and not view.window().isMinimized()

    def _can_queue(self, view):
        return True

    def _scene_ready(self, view):
        return True

    def request(self, view):
        if self._pending:
            return
        window = self._window_ref() if self._window_ref is not None else None
        if (not self._submitted or not self._can_queue(view) or self._dispatching
                or window is None or window is not view.window()):
            QWidget.update(view)
            return
        # 同窗 UpdateRequest 由 Qt 合并，保留普通控件的真实更新区域。
        self._pending = True
        self._request_size = window.size()
        QCoreApplication.postEvent(window, QEvent(QEvent.UpdateRequest), Qt.LowEventPriority.value)

    def _can_dispatch(self, view, window):
        handle = window.windowHandle()
        if (not self._submitted or not self._scene_ready(view)
                or self._target != (view.size(), view.devicePixelRatioF())
                or handle is None or not handle.isExposed() or window.isMinimized()
                or view.nativeParentWidget() is not window or view.testAttribute(Qt.WA_NativeWindow)
                or window.testAttribute(Qt.WA_DontShowOnScreen)
                or not view.testAttribute(Qt.WA_OpaquePaintEvent) or view.rhi() is None):
            return False
        widget = view
        while widget is not None:
            if widget.graphicsEffect() is not None or widget.testAttribute(Qt.WA_WState_InPaintEvent):
                return False
            widget = widget.parentWidget()
        return True

    def eventFilter(self, obj, event):  # noqa: N802
        # 顶层窗口循环回收时，Qt 可能仍在给已清空 Python 属性的过滤器投递事件。
        if (getattr(self, "_pending", False) and event.type() == QEvent.UpdateRequest
                and getattr(self, "_window_ref", None) is not None and obj is self._window_ref()):
            self._pending = False
            view = self.parent()
            if self._active(view) and view.isVisible() and view.updatesEnabled():
                if self._request_size is not None and obj.size() != self._request_size:
                    # 顶层尺寸已改变，子布局可能还未收到 resizeEvent。让布局
                    # 先更新纹理。每次最多让出一次，连续缩放也能更新固定视口。
                    self.request(view)
                    self._request_size = None
                elif self._can_dispatch(view, obj):
                    # 仅更新 QRhiWidget 已有的离屏目标，Qt 随后执行原有的合成和提交。
                    self._dispatching = True
                    self.invalidate()
                    try:
                        QCoreApplication.sendEvent(view, QPaintEvent(view.rect()))
                    finally:
                        self._dispatching = False
                    # 绘制被外部过滤或目标失效，交还给 Qt 的正常更新流程。
                    if self._target is None and isValid(view) and self._initialized(view):
                        QWidget.update(view)
                else:
                    QWidget.update(view)
        return super().eventFilter(obj, event)
