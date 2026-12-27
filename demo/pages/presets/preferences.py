# -*- coding: utf-8 -*-
"""居中设置页。只改变本次示例的偏好，绝不修改系统或手册设置。"""

from InstructionX_UIKit.components import Switch
from InstructionX_UIKit.layouts import CenteredContainer

from ...manual.primitives import Rule, label
from .common import Panel, Symbol, row


_SECTIONS = (
    ("消息", "bell", "primary", ("接收提及", True), ("显示摘要", False)),
    ("日历", "calendar", "success", ("会议提醒", True), ("周末静音", True)),
    ("阅读", "book", "warning", ("记住位置", True), ("自动翻页", False)),
    ("草稿", "journal-page", "success", ("自动保存", True), ("保留历史", True)),
    ("协作", "user", "primary", ("显示在线", False), ("允许评论", True)),
    ("隐私", "shield-check", "danger", ("模糊预览", False), ("隐藏作者", False)),
)


class Preferences(CenteredContainer):
    def __init__(self):
        cards = []
        self.options = []
        self._defaults = []
        for title, symbol, tone, *options in _SECTIONS:
            card = Panel(gap="space.3")
            head = row("space.3")
            head.addWidget(Symbol(card, symbol, tone))
            head.addWidget(label(card, title, "title.md", "semibold"), 1)
            card.body.addLayout(head)
            card.body.addWidget(Rule(card))
            for name, default in options:
                line = row()
                option = Switch(checked=default, parent=card)
                option.setAccessibleName(f"{title}，{name}")
                line.addWidget(label(card, name, "lg"))
                line.addStretch(1)
                line.addWidget(option)
                self.options.append(option)
                self._defaults.append(default)
                card.body.addLayout(line)
            cards.append(card)
        super().__init__(
            title="工作区偏好", subtitle="对预览中的工作区设置通知和内容偏好。",
            actions=[("恢复默认", "text"), ("保存", "primary")], cards=cards,
            note="这些设置仅保存在本次预览里。可以先修改多项，再一起保存。",
        )
        self._saved = tuple(self._defaults)
        self.action_buttons[0].clicked.connect(self._reset)
        self.action_buttons[1].clicked.connect(self._save)
        for option in self.options:
            option.toggled.connect(self._dirty)
        self._dirty()

    def _values(self):
        return tuple(option.isChecked() for option in self.options)

    def _dirty(self):
        current = self._values()
        count = sum(x != y for x, y in zip(current, self._saved))
        restore, save = self.action_buttons
        restore.setEnabled(current != tuple(self._defaults))
        save.setEnabled(bool(count))
        save.setText(f"保存 {count} 项" if count else "已保存")

    def _save(self):
        self._saved = self._values()
        self._dirty()

    def _reset(self):
        for option, default in zip(self.options, self._defaults):
            option.setChecked(default)
