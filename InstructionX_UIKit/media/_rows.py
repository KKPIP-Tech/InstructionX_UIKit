# -*- coding: utf-8 -*-
"""媒体工具栏按原生尺寸分行，保留原控件、顺序和编辑焦点。"""

from PySide6.QtCore import QEvent, QSize
from PySide6.QtWidgets import (
    QAbstractButton, QBoxLayout, QComboBox, QHBoxLayout, QLineEdit, QSizePolicy, QVBoxLayout, QWidget,
)

from ..theme import T


class _ColumnHost(QWidget):
    """保留自然首选尺寸与行高，收窄时只需容纳最宽的一栏。"""

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        row = self.layout()
        if row and row.direction() in (QBoxLayout.LeftToRight, QBoxLayout.RightToLeft):
            width = max((row.itemAt(i).minimumSize().width() for i in range(row.count())), default=0)
            hint.setWidth(min(width, hint.width()))
        return hint


def responsive_body(column, stretch=1):
    """让单栏布局先获得新宽度，避免上一帧的多栏最小宽度拦截缩窗。"""
    body = _ColumnHost(column.parentWidget())
    row = QHBoxLayout(body)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(T("layout.gutter"))
    column.addWidget(body, stretch)
    return row


class ToolRow(QWidget):
    """允许收窄的操作行。仅在行分组或所需宽度变化时重排布局项。"""

    def __init__(self, parent):
        super().__init__(parent)
        self._items = []
        self._lines = []
        self._last = ()
        self._gap = T("layout.inline.gap")
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(self._gap)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._append_line()

    def _append_line(self):
        line = QHBoxLayout()
        line.setSpacing(self._gap)
        self._box.addLayout(line)
        self._lines.append(line)

    def addWidget(self, widget, stretch=0):
        self._items.append((widget, stretch))
        self._lines[0].addWidget(widget, stretch)

    def addStretch(self, stretch=1):
        self._items.append((None, stretch))
        self._lines[0].addStretch(stretch)

    def minimumSizeHint(self):
        # 父布局只需要预留当前行高。横向不能继承整行的最小宽度。
        return QSize(0, self._box.minimumSize().height())

    def event(self, event):
        if event.type() == QEvent.LayoutRequest and self.isVisible():
            self._flow()
        return super().event(event)

    def showEvent(self, event):
        self._flow()
        super().showEvent(event)

    def resizeEvent(self, event):
        # 隐藏页在分配宽度前只有 Qt 的占位尺寸，不能用它撑大整个窗口。
        if self.isVisible():
            self._flow()
        super().resizeEvent(event)

    @staticmethod
    def _width(widget):
        width = widget.sizeHint().width()
        if isinstance(widget, QComboBox):
            # 选项可由宿主在显示后替换，首显时缓存的尺寸不一定适用。
            label = widget.fontMetrics().horizontalAdvance(widget.currentText())
            unit = T("layout.control.h.md")
            width = min(max(width, label + unit * 2), unit * 10)
        elif isinstance(widget, QLineEdit):
            width = min(width, T("layout.control.h.md") * 3)
        return min(widget.maximumWidth(), max(width, widget.minimumWidth()))

    def _flow(self):
        if not self._items:
            return
        groups = [[]]
        used = 0
        space = None
        for index, (widget, stretch) in enumerate(self._items):
            if widget is None:
                space = index
                continue
            if widget.isHidden():
                continue
            width = self._width(widget)
            if used and used + self._gap + width > self.width():
                groups.append([])
                used = 0
            if used and space is not None:
                groups[-1].append((space, 1))
            space = None
            # 按首选宽度分配伸缩比例，避免同一行的短输入框挤掉长选项。
            groups[-1].append((index, width * stretch))
            used += width + (self._gap if used else 0)
        # 最后两个相邻按钮能一起放下时，避免留一个操作独占整行。
        if len(groups) > 1 and len(groups[-1]) == 1 and len(groups[-2]) > 2:
            previous = self._items[groups[-2][-1][0]][0]
            last = self._items[groups[-1][0][0]][0]
            if (isinstance(previous, QAbstractButton) and isinstance(last, QAbstractButton)
                    and self._width(previous) + self._gap + used <= self.width()):
                groups[-1].insert(0, groups[-2].pop())
        if groups == self._last:
            return
        self._last = groups
        for line in self._lines:
            while line.count():
                line.takeAt(0)
        while len(self._lines) < len(groups):
            self._append_line()
        for line, members in zip(self._lines, groups):
            for index, weight in members:
                widget = self._items[index][0]
                if widget is None:
                    line.addStretch(weight)
                else:
                    line.addWidget(widget, weight)
        # 保留隐藏控件的布局归属，使它重新显示时仍会触发 LayoutRequest。
        for widget, _ in self._items:
            if widget is not None and widget.isHidden():
                self._lines[0].addWidget(widget)
        self.updateGeometry()
