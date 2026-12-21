# -*- coding: utf-8 -*-
"""审阅收件箱。在列表切换时保留每条的批注草稿及处理状态。"""

from PySide6.QtWidgets import QWidget

from InstructionX_UIKit.components import ProgressBar, TextArea
from InstructionX_UIKit.layouts import MasterDetail

from ...manual.primitives import Rule, column, label
from .common import row


_RECORDS = (
    ("首页导航改版", "林澄   ·   交互设计   ·   10:42",
     "团队计划将顶部导航的次要操作移入菜单。请在窄窗口确认每个入口都可以通过键盘访问，并记录影响阅读的细节。"),
    ("搜索结果排序", "周楚   ·   搜索体验   ·   09:35",
     "完全匹配的组件名优先显示，其次是方法名和中文描述。请尝试用一个方法名和一个中文词查找同一条目。"),
    ("深色界面对比度", "顾言   ·   视觉检查   ·   昨天",
     "请在深色模式下检查次要文字、图标和分隔线。注意区分已选项、不可用项和键盘焦点。"),
    ("插图尺寸适配", "林澄   ·   图形设计   ·   昨天",
     "封面图需要兼顾桌面与竖向阅读。请切换预览宽度，确认插图保持正确比例，正文不会被截断。"),
    ("空结果指引", "周楚   ·   内容设计   ·   周一",
     "搜索没有匹配项时，让用户知道如何调整关键词或移除筛选。请确认可以一步返回完整列表。"),
)


class Inbox(MasterDetail):
    def __init__(self):
        super().__init__(
            title="审阅收件箱", items=_RECORDS, actions=[("完成审阅", "primary"), ("下一条", "default")],
        )
        self._notes = [""] * len(_RECORDS)
        self._reviewed = set()
        slot = QWidget()
        body = column(slot)
        body.addWidget(Rule(slot))
        head = row()
        head.addWidget(label(slot, "审阅笔记", "title.sm", "semibold"))
        head.addStretch(1)
        self.status = label(slot, "", "md", role="secondary")
        head.addWidget(self.status)
        body.addLayout(head)
        self.note = TextArea(placeholder="为这条记录写下意见，切换时保留草稿。", parent=slot)
        self.note.setAcceptRichText(False)
        self.note.set_rows(5)
        self.note.setAccessibleName("当前记录的审阅意见")
        self.note.textChanged.connect(self._edit)
        body.addWidget(self.note)
        self.progress = ProgressBar(show_info=False, parent=slot)
        self.progress.setAccessibleName("审阅完成比例")
        body.addWidget(self.progress)
        self.set_detail_widget(slot)
        self.currentChanged.connect(self._select_record)
        self.action_buttons[0].clicked.connect(self._toggle)
        self.action_buttons[1].clicked.connect(self._next)
        self._select_record(0)

    def _edit(self):
        self._notes[self.current_index()] = self.note.toPlainText()

    def _select_record(self, index):
        self.note.setPlainText(self._notes[index])
        self._state()

    def _state(self):
        done = self.current_index() in self._reviewed
        count = len(self._reviewed)
        self.status.setText(("已审阅" if done else "待处理") + f"   ·   总进度 {count}/{len(_RECORDS)}")
        self.progress.setValue(round(100 * count / len(_RECORDS)))
        self.action_buttons[0].setText("重新打开" if done else "完成审阅")
        self.action_buttons[0].set_variant("default" if done else "primary")

    def _toggle(self):
        index = self.current_index()
        if index in self._reviewed:
            self._reviewed.remove(index)
        else:
            self._reviewed.add(index)
        self._state()

    def _next(self):
        self.set_current_index((self.current_index() + 1) % len(_RECORDS))
