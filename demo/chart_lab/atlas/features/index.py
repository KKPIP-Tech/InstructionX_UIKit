# -*- coding: utf-8 -*-
"""当前图表的特性索引。只搜索本条目的公开参数，不创建额外图表。"""

from PySide6.QtCore import QEvent, Qt, QSize, Signal
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QWidget

from InstructionX_UIKit.components import CheckBox, LineEdit, Popover
from InstructionX_UIKit.theme import T, set_font
from ....manual.primitives import Link, column, label
from ..browse import _normalize
from .fields import paths, terms


class FeatureIndex(Popover):
    picked = Signal(str)
    cleared = Signal(str)
    reset = Signal()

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
        self.tip = label(content, "", "sm", role="secondary")
        body.addWidget(self.tip)
        self.clear = Link("恢复此项", parent=content, scale="md", height="space.6")
        self.reset_all = Link("恢复全部", parent=content, scale="md", height="space.6")
        self.jump = Link("调节此项", parent=content, scale="md", height="space.6", after="nav-arrow-right")
        actions = QHBoxLayout()
        actions.setSpacing(T("space.3"))
        actions.addWidget(self.clear)
        actions.addWidget(self.reset_all)
        actions.addStretch()
        actions.addWidget(self.jump)
        body.addLayout(actions)
        self.set_content(content)
        self._fields = {}
        self._values = {}
        self.search.textChanged.connect(self._filter)
        self.search.installEventFilter(self)
        self.search.returnPressed.connect(self._enter)
        self.modified.toggled.connect(self._filter)
        self.jump.clicked.connect(self._enter)
        self.reset_all.clicked.connect(self._reset)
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
        query = tuple(map(_normalize, self.search.text().split()))
        selected = self.items.currentItem()
        keep = selected.data(Qt.UserRole) if selected else None
        self.items.clear()
        self.reset_all.setEnabled(bool(self._values))
        row = 0
        for group, keys in self._groups.items():
            for key in keys:
                field = self._fields[key]
                targets = " ".join(paths(field))
                if query:
                    words = tuple(map(_normalize, terms(group, field)))
                    if any(not any(term in word for word in words) for term in query):
                        continue
                if self.modified.isChecked() and key not in self._values:
                    continue
                value = field.describe(self._values.get(key,field.initial()))
                title = f"{group}  /  {field.title}    {value}"
                if key in self._values:
                    title += "    已修改" if field.active(self._values,self._fields) else "    暂未启用"
                if key == keep:
                    row = self.items.count()
                entry = QListWidgetItem(title, self.items)
                entry.setData(Qt.UserRole, key)
                entry.setToolTip("\n".join(filter(None, (title, field.hint, targets))))
                entry.setSizeHint(QSize(0, T("layout.nav.row_h")))
        self.items.setCurrentRow(row)
        self._describe(self.items.currentItem())

    def _describe(self, current, *_):
        key = current.data(Qt.UserRole) if current else ""
        self.clear.setEnabled(key in self._values)
        self.jump.setEnabled(current is not None)
        if current:
            field = self._fields[key]
            info = "、".join(paths(field))
            note = field.hint
            if not note and field.choices:
                note = "、".join(name for name, _ in field.choices)
            if not note and field.bounds:
                low, high, step = field.bounds
                note = f"可选范围  {low:g} – {high:g}    步长  {step:g}"
            if not note and field.token:
                note = "可指定颜色，恢复此项后跟随主题。"
            if not note and field.limit:
                note = f"最多输入 {field.limit} 个字符。"
            note = note or "可开启或关闭此项。"
        else:
            info = "没有匹配的选项" if self.search.text() else "还没有修改选项"
            note = "可以按名称、取值或配置字段搜索。"
        self.details.setText(self.details.fontMetrics().elidedText(info, Qt.ElideMiddle, self.items.width()))
        self.details.setToolTip(info)
        self.tip.setText(self.tip.fontMetrics().elidedText(note, Qt.ElideRight, self.items.width()))
        self.tip.setToolTip(note)
        self.tip.setAccessibleDescription(note)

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

    def _reset(self):
        self.reset.emit()
        self._filter()

    def _restore(self):
        item = self.items.currentItem()
        if item:
            self.cleared.emit(item.data(Qt.UserRole))
            self._filter()
