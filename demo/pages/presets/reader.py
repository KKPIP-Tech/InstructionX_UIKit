# -*- coding: utf-8 -*-
"""分栏阅读器。目录、文章和阅读进度在本次预览中同步。"""

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit.components import Button, CheckBox, ProgressBar
from InstructionX_UIKit.layouts import SplitPanel
from InstructionX_UIKit.theme import T, ThemeManager

from ...manual.primitives import Rule, column, icon, label
from .common import Symbol, row

_GUIDES = (
    ("排版", "book", "primary", (
        ("标题层级", "让读者在几秒内找到这一页最重要的信息。",
         "先用一句话写下页面的任务。把这句话压缩成标题，再把前提和限制放到下方的摘要。"),
        ("行长与留白", "长文适合稳定的版心。",
         "拉宽工作区时为文字设置最大宽度。多余的空间可以留给目录或注释，让行首更容易找到。"),
        ("辅助信息", "用层次把说明与操作分开。",
         "对日期和单位使用次要文本颜色。错误原因要保留足够的对比度，放在对应输入框旁。"),
    )),
    ("导航", "view-columns-3", "success", (
        ("从目录到内容", "在层级较多的页面里保留当前位置。",
         "选中目录中的一项后，更新第二栏的条目。重新进入目录时恢复上次读到的条目。"),
        ("窄屏访问", "减少列数时保留每一个入口。",
         "把左侧目录收进菜单，中间列表改用下拉选择。两种访问方式共享当前选择。"),
    )),
    ("输入", "journal-page", "warning", (
        ("键盘顺序", "让焦点顺序和阅读顺序一致。",
         "沿布局逐项按下 Tab，确认焦点能到达所有交互项。用空格切换当前复选框，再按 Shift + Tab 回退。"),
        ("即时反馈", "让操作结果出现在用户刚才关注的位置。",
         "勾选页面下方的复选框，观察阅读进度如何更新。切换目录后再回来，检查勾选状态。"),
        ("清空与恢复", "一次重置只影响相关的输入。",
         "将恢复操作放在对应内容旁。对于跨多个页面的修改，在操作前明确写出影响范围。"),
    )),
)


class Reader(SplitPanel):
    def __init__(self):
        page = QWidget()
        super().__init__(nav_items=[group[0] for group in _GUIDES], content=page)
        self._section = 0
        self._index = [0] * len(_GUIDES)
        self._read = {(0, 1)}
        self._total = sum(len(group[-1]) for group in _GUIDES)
        for i, button in enumerate(self.nav_buttons):
            button.clicked.connect(lambda checked, x=i: self._open(x))
        ThemeManager.instance().theme_changed.connect(self._icons)
        body = column(page, "space.4")
        head = row()
        self.symbol = Symbol(page, "book")
        head.addWidget(self.symbol)
        self.path = label(page, "", "md", "medium", "secondary")
        head.addWidget(self.path)
        head.addStretch(1)
        self.number = label(page, "", "md", role="secondary")
        head.addWidget(self.number)
        body.addLayout(head)
        self.title = label(page, "", "display", "bold", wrap=True)
        self.lead = label(page, "", "title.sm", "medium", wrap=True)
        self.paragraph = label(page, "", "lg", role="secondary", wrap=True)
        for text in (self.title, self.lead, self.paragraph):
            body.addWidget(text)
        body.addStretch(1)
        body.addWidget(Rule(page))
        tools = row()
        self.done = CheckBox("已读", parent=page)
        self.done.clicked.connect(self._mark)
        tools.addWidget(self.done)
        tools.addStretch(1)
        self.next = Button("下一篇", variant="primary", parent=page)
        self.next.clicked.connect(self._next)
        tools.addWidget(self.next)
        body.addLayout(tools)
        self.progress = ProgressBar(parent=page)
        self.progress.setAccessibleName("总阅读进度")
        body.addWidget(self.progress)
        self.list_widget.currentRowChanged.connect(self._show)
        self._open(0)

    def _icons(self):
        for button, (_, symbol, _, _) in zip(self.nav_buttons, _GUIDES):
            button.setIcon(icon(symbol, T("space.4"), "text.secondary"))
        for i in range(self.list_widget.count()):
            done = (self._section, i) in self._read
            item = self.list_widget.item(i)
            item.setIcon(icon("check-circle" if done else "empty-page", T("space.4"),
                              "success" if done else "text.secondary"))
            item.setToolTip(_GUIDES[self._section][-1][i][1])
            item.setSizeHint(QSize(0, T("space.10")))

    def _open(self, section):
        self._section = section
        self.list_widget.clear()
        self.list_widget.addItems([item[0] for item in _GUIDES[section][-1]])
        self._icons()
        self.list_widget.setCurrentRow(self._index[section])

    def _show(self, index):
        if index < 0:
            return
        self._index[self._section] = index
        group, symbol, tone, items = _GUIDES[self._section]
        title, lead, paragraph = items[index]
        self.symbol.name, self.symbol.tone = symbol, tone
        self.symbol.update()
        self.path.setText(f"阅读指南   /   {group}")
        self.number.setText(f"{index + 1} / {len(items)}")
        self.title.setText(title)
        self.lead.setText(lead)
        self.paragraph.setText(paragraph)
        self.done.setChecked((self._section, index) in self._read)
        self.progress.setValue(round(100 * len(self._read) / self._total))
        self.next.setText("下一篇" if index + 1 < len(items) else "下个目录")

    def _mark(self, checked):
        key = (self._section, self.list_widget.currentRow())
        if checked:
            self._read.add(key)
        else:
            self._read.discard(key)
        self._icons()
        self.progress.setValue(round(100 * len(self._read) / self._total))

    def _next(self):
        index = self.list_widget.currentRow() + 1
        if index < self.list_widget.count():
            self.list_widget.setCurrentRow(index)
        else:
            next_section = (self._section + 1) % len(_GUIDES)
            self._index[next_section] = 0
            self.nav_buttons[next_section].click()
