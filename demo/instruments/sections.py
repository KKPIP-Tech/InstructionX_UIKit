# -*- coding: utf-8 -*-
"""多图层手册按可见范围创建示例，首次定位前只保留标题和正文空间。"""

from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtWidgets import QScrollArea
from shiboken6 import isValid

from InstructionX_UIKit.theme import T
from ..pages.common import Card
from .overlays import populate


class LayerSection(Card):
    """第一次进入可见区或跳到锚点时创建，后续保留本节的手动量测和播放位置。"""

    def __init__(self, code, name, title, lesson, *, deferred):
        super().__init__(name + " · " + title, description=lesson.action)
        self.instrument_anchor = name
        self._pending = code, name, title, lesson
        self._area = None
        self._check = QTimer(self, singleShot=True)
        self._check.timeout.connect(self._visible)
        if deferred:
            # 给仪表、操作栏和代码块预留位置，跳过本节时不请求地图或创建设备表面。
            controls = 4*T("layout.control.h.md")+6*T("layout.card.gap")
            code_height = 22*self.fontMetrics().lineSpacing()
            self.setMinimumHeight(400+controls+code_height)
            self.setFocusPolicy(Qt.TabFocus)
        else:
            self.prepare_example()

    def prepare_example(self):
        if not self._pending:
            return
        content, self._pending = self._pending, None
        self._detach()
        self.setMinimumHeight(0)
        self.setFocusPolicy(Qt.NoFocus)
        populate(self, *content)
        self.updateGeometry()

    def _detach(self):
        self._check.stop()
        if self._area is not None and isValid(self._area):
            for obj in (self._area.widget(), self._area.viewport()):
                if obj is not None:
                    obj.removeEventFilter(self)
        self._area = None

    def showEvent(self, event):
        super().showEvent(event)
        if self._pending:
            obj = self.parentWidget()
            while obj is not None and not isinstance(obj, QScrollArea):
                obj = obj.parentWidget()
            if obj is None:
                self.prepare_example()
                return
            self._area = obj
            obj.widget().installEventFilter(self)
            obj.viewport().installEventFilter(self)
            self._check.start(0)

    def hideEvent(self, event):
        if getattr(self, "_pending", None) and isValid(self._check):
            self._detach()
        super().hideEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if self._pending:
            self.prepare_example()
            if live := getattr(self, "live", None):
                live.toggle.setFocus(event.reason())

    def eventFilter(self, obj, event):
        if (event.type() in (QEvent.Move, QEvent.Resize) and getattr(self, "_pending", None)
                and isValid(self._check)):
            self._check.start(0)
        return False

    def _visible(self):
        if self._area is None or not self.isVisible():
            return
        port = self._area.viewport()
        top = self.mapTo(port, QPoint()).y()
        if top < port.height()+T("layout.gutter") and top+self.height() > 0:
            self.prepare_example()
