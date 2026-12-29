# -*- coding: utf-8 -*-
"""当前图表的特性索引。只搜索本条目的公开参数，不创建额外图表。"""

from PySide6.QtCore import QEvent, Qt, QSize, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QWidget

from InstructionX_UIKit.components import CheckBox, LineEdit, Popover
from InstructionX_UIKit.theme import T, set_font
from ....manual.primitives import Link, column, label
from .fields import paths


class FeatureIndex(Popover):
    picked = Signal(str)
    cleared = Signal(str)

    def __init__(self, parent):
        super().__init__("图表特性", parent=parent)
        content = QWidget(self)
        body = column(content, "space.2")
        self.search = LineEdit(placeholder="搜索选项、取值或配置字段", clearable=True, size="sm", parent=content)
        self.search.setAccessibleName("搜索图表特性")
        body.addWidget(self.search)
        self.modified = CheckBox("只看已修改", size="sm", parent=content)
        body.addWidget(self.modified)
        self.items = QListWidget(content)
        self.items.setAccessibleName("图表特性列表")
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.setUniformItemSizes(True)
        self.items.setFixedSize(T("layout.sidebar.w")+T("space.16")*2, T("layout.nav.row_h")*7+T("space.1"))
        set_font(self.items)
        body.addWidget(self.items)
        self.details = label(content, "", "sm", role="secondary")
        body.addWidget(self.details)
        self.clear = Link("恢复此项", parent=content, scale="md", height="space.6")
        body.addWidget(self.clear, 0, Qt.AlignLeft)
        self.set_content(content)
        self._fields = {}
        self._values = {}
        self.search.textChanged.connect(self._filter)
        self.search.installEventFilter(self)
        self.search.returnPressed.connect(self._enter)
        self.modified.toggled.connect(self._filter)
        self.items.itemClicked.connect(self._pick)
        self.items.itemActivated.connect(self._pick)
        self.items.currentItemChanged.connect(self._describe)
        self.clear.clicked.connect(self._restore)

    def browse(self, anchor, groups, fields, values):
        self._fields, self._values = fields, values
        self._groups = groups
        self.modified.setChecked(False)
        self.search.clear()
        self._filter()
        self.show_for(anchor)
        self.search.setFocus(Qt.PopupFocusReason)

    def _filter(self, *_):
        query = self.search.text().strip().casefold().split()
        self.items.clear()
        for group, keys in self._groups.items():
            for key in keys:
                if self.modified.isChecked() and key not in self._values:
                    continue
                field = self._fields[key]
                targets = " ".join(paths(field))
                options = " ".join(name for name, _ in field.choices)
                keywords = f"{group} {field.title} {field.hint} {targets} {options}".casefold()
                if any(term not in keywords for term in query):
                    continue
                title = f"{group}  /  {field.title}"
                if key in self._values:
                    title += "    已修改"
                entry = QListWidgetItem(title, self.items)
                entry.setData(Qt.UserRole, key)
                entry.setToolTip(targets)
                entry.setSizeHint(QSize(0, T("layout.nav.row_h")))
        self.items.setCurrentRow(0)
        self._describe(self.items.currentItem())

    def _describe(self, current, *_):
        key = current.data(Qt.UserRole) if current else ""
        self.clear.setEnabled(key in self._values)
        if current:
            info = "、".join(paths(self._fields[key]))
        else:
            info = "没有匹配的选项" if self.search.text() else "还没有修改选项"
        self.details.setText(self.details.fontMetrics().elidedText(info, Qt.ElideMiddle, self.items.width()))
        self.details.setToolTip(info)

    def eventFilter(self, watched, event):
        if watched is self.search and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Up, Qt.Key_Down) and self.items.count():
                step = 1 if event.key() == Qt.Key_Down else -1
                self.items.setCurrentRow((self.items.currentRow()+step) % self.items.count())
                return True
        return super().eventFilter(watched, event)

    def _enter(self):
        if item := self.items.currentItem():
            self._pick(item)

    def _pick(self, item):
        if self.isVisible():
            key = item.data(Qt.UserRole)
            self.hide()
            self.picked.emit(key)

    def _restore(self):
        item = self.items.currentItem()
        if item:
            self.cleared.emit(item.data(Qt.UserRole))
            self._filter()
