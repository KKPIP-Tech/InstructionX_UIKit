# -*- coding: utf-8 -*-
"""媒体纹理与普通输入控件使用同一个 Qt 顶层窗口提交。"""

from PySide6.QtCore import Qt
from shiboken6 import isValid

from .._rhi_activity import RhiActivity


class MediaComposition:
    """只刷新已提交且可见的不透明表面。尺寸、DPR 和设备变化先交还给 Qt。"""

    def _init_composition(self):
        self._composition = RhiActivity(self)
        self.frameSubmitted.connect(self._composition.submitted)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

    def refresh_frame(self):
        if self.isVisible() and not self.window().isMinimized():
            self._composition.request(self)

    def _suspend(self):
        self._composition.invalidate()

    def _restore(self):
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self._composition.attach():
            self._restore()

    def hideEvent(self, event):
        activity = getattr(self, "_composition", None)
        if activity is not None and isValid(activity):
            activity.invalidate()
            if not event.spontaneous():
                activity.detach()
        super().hideEvent(event)

    def resizeEvent(self, event):
        self._composition.invalidate()
        super().resizeEvent(event)
