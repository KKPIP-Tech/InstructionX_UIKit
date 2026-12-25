# -*- coding: utf-8 -*-
"""多图层手册按可见范围创建示例，首次定位前只保留标题和正文空间。"""

from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtWidgets import QScrollArea, QWidget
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
        self._focus = QTimer(self, singleShot=True)
        self._focus.timeout.connect(self._reveal)
        self._settle = False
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
        populate(self, *content)
        self._order()
        self.setFocusPolicy(Qt.NoFocus)
        self.updateGeometry()

    def _order(self):
        # 运行时创建的控件默认排到整个主窗口末尾，在原有章节位置依次插回。
        previous = self if self.focusPolicy() & Qt.TabFocus else None
        for index in range(self.layout().count()):
            root = self.layout().itemAt(index).widget()
            if root is None:
                continue
            for child in (root, *root.findChildren(QWidget)):
                # 下拉列表属于独立弹窗，不能插入手册主窗口的 Tab 顺序。
                if child.focusPolicy() & Qt.TabFocus and child.window() is self.window():
                    child.installEventFilter(self)
                    if previous is not None:
                        QWidget.setTabOrder(previous, child)
                    previous = child
        self._last = previous

    def _reveal(self):
        widget = self.focusWidget()
        if widget is None or not self.isVisible() or not widget.hasFocus():
            return
        area = self.parentWidget()
        while area is not None and not isinstance(area, QScrollArea):
            area = area.parentWidget()
        if area is None:
            return
        bar = area.verticalScrollBar()
        gap = T("layout.page.pad")
        if widget is getattr(getattr(self, "live", None), "toggle", None):
            bar.setValue(self.mapTo(area.widget(), QPoint()).y()-gap)
        else:
            top = widget.mapTo(area.widget(), QPoint()).y()
            end = top+widget.height()+gap-area.viewport().height()
            bar.setValue(min(top-gap, max(end, bar.value())))
        if self._settle:
            # 新建代码区先按实际宽度折行，再复核从章节末尾进入的焦点位置。
            self._settle = False
            self._focus.start(0)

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
                target = self._last if event.reason() == Qt.BacktabFocusReason else live.toggle
                target.setFocus(event.reason())
                self._settle = True
                self._focus.start(0)

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.FocusIn and event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
                and getattr(self, "_focus", None) is not None and isValid(self._focus)):
            self._focus.start(0)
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
