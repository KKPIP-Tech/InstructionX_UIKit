# -*- coding: utf-8 -*-
"""仅在弹层打开期间跟踪锚点及其祖先的移动、缩放和可见性。"""

from weakref import ref

from PySide6.QtCore import QEvent, QObject, QTimer
from shiboken6 import isValid


class PopupAnchor(QObject):
    """把同一轮布局事件合并为一次定位，不延长锚点或窗口的生命周期。"""

    def __init__(self, popup, reposition):
        super().__init__(popup)
        self._targets = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(reposition)
        popup.installEventFilter(self)

    def follow(self, anchor):
        self._detach()
        target = anchor
        while target is not None:
            target.installEventFilter(self)
            self._targets.append(ref(target))
            if target.isWindow():
                break
            target = target.parentWidget()

    def _detach(self):
        self._timer.stop()
        for get_target in self._targets:
            target = get_target()
            if target is not None and isValid(target):
                target.removeEventFilter(self)
        self._targets.clear()

    def eventFilter(self, watched, event):  # noqa: N802
        if not getattr(self, "_targets", None) or not isValid(self):
            return False
        popup = self.parent()
        kind = event.type()
        if watched is popup:
            if kind == QEvent.Hide:
                self._detach()
        elif kind in (QEvent.Hide, QEvent.Destroy, QEvent.ParentAboutToChange):
            self._detach()
            popup.hide()
        elif kind in (QEvent.Move, QEvent.Resize, QEvent.DevicePixelRatioChange):
            if not self._timer.isActive():
                self._timer.start(0)
        return False
