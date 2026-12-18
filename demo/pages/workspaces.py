# -*- coding: utf-8 -*-
"""桌面工作区组件演示。内容、标签恢复和保存策略由 Demo 提供。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

from InstructionX_UIKit.components import Button, TextArea
from InstructionX_UIKit.desktop import TabWorkspace
from InstructionX_UIKit.theme import T, set_font, set_property

from .common import Card, flow_row, make_page


def _status(parent):
    label = QLabel(parent)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    set_font(label, "sm")
    set_property(label, "role", "secondary")
    return label


def _note(parent, title: str, text: str) -> TextArea:
    note = TextArea(placeholder="输入笔记", min_rows=4, parent=parent)
    note.setAccessibleName(title)
    note.setPlainText(text)
    return note


class TabExample(Card):
    """固定首页，最多八个标签，保留最近一次关闭的笔记。"""

    def __init__(self, parent=None):
        super().__init__("临时笔记", parent=parent)
        self.tabs = TabWorkspace(parent=self)
        self.tabs.setMinimumHeight(T("layout.control.h.md") * 8)
        self.add_button = Button("新建笔记", variant="primary", parent=self)
        self.close_button = Button("关闭当前标签", parent=self)
        self.reopen_button = Button("恢复上次关闭", parent=self)
        self.status = _status(self)
        self.layout().addWidget(flow_row(self.add_button, self.close_button, self.reopen_button))
        self.layout().addWidget(self.tabs)
        self.layout().addWidget(self.status)
        self._last = None
        self._serial = 0
        home = _note(self, "使用说明", "首页常驻。其余标签可以编辑、拖动排序和关闭。")
        home.setReadOnly(True)
        self.tabs.add_tab("home", home, "首页", closable=False)
        self.tabs.tab_close_requested.connect(self._close)
        self.tabs.currentChanged.connect(self._refresh)
        self.tabs.tabBar().tabMoved.connect(self._refresh)
        self.add_button.clicked.connect(self._add)
        self.close_button.clicked.connect(self._close_current)
        self.reopen_button.clicked.connect(self._reopen)
        self._add()
        self._add()
        self.tabs.set_current_tab("note-1")

    def _add(self):
        self._serial += 1
        key = f"note-{self._serial}"
        title = f"笔记 {self._serial}"
        self.tabs.add_tab(key, _note(self, title, f"{title}\n可以改写这里的内容。"), title)
        self.tabs.set_current_tab(key)
        self._refresh()

    def _close_current(self):
        self._close(self.tabs.current_tab_id)

    def _close(self, key: str):
        if not key or key == "home":
            return
        title = self.tabs.tabText(self.tabs.index_of(key))
        note = self.tabs.remove_tab(key)
        if note is None:
            return
        self._last = (key, title, note.toPlainText())
        note.deleteLater()
        self._refresh()

    def _reopen(self):
        if self._last is None:
            return
        key, title, text = self._last
        self._last = None
        self.tabs.add_tab(key, _note(self, title, text), title)
        self.tabs.set_current_tab(key)
        self._refresh()

    def _refresh(self, *_args):
        room = self.tabs.count() < 8
        self.add_button.setEnabled(room)
        self.close_button.setEnabled(self.tabs.current_tab_id != "home")
        self.reopen_button.setEnabled(room and self._last is not None)
        order = "  /  ".join(self.tabs.tab_ids)
        self.status.setText(f"当前标识 {self.tabs.current_tab_id}    标签顺序 {order}")


def create_tabs_page() -> QWidget:
    """标签工作区的独立入口。"""
    return make_page(
        "TabWorkspace 标签工作区",
        "拖动标签可调整顺序，标签标识始终保持不变。修改一条笔记并关闭，再恢复上次关闭的记录。"
        "此页最多打开 8 个标签。",
        [TabExample()],
    )
