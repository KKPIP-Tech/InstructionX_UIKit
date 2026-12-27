# -*- coding: utf-8 -*-
"""圣杯布局中的本地写作工作台，分别保留各篇的编辑内容和检查项。"""

from PySide6.QtWidgets import QWidget

from InstructionX_UIKit.components import CheckBox, ProgressBar, Statistic, TextArea
from InstructionX_UIKit.layouts import HolyGrail
from InstructionX_UIKit.theme import T, ThemeManager, set_font

from ...manual.primitives import Rule, column, icon, label
from .common import row

_DRAFTS = (
    ("引言", "城市漫步", "book",
     "如果只留半天认识一座城市，我会把第一站选在河边。\n\n"
     "沿河的小路串起桥、集市和几家很早开门的咖啡馆。过第二座桥时，记得回头看一眼，"
     "晨光正好落在旧仓库的红砖墙上。\n\n"
     "这份路线从东岸开始，走完全程大约需要两个小时。"),
    ("行程", "从渡口到灯塔", "map-pin",
     "09:00  在老渡口会合。\n\n09:40  经过旧仓库，在市集补充饮水。\n\n"
     "10:30  到达灯塔，沿林荫步道返回。"),
    ("后记", "下一次出发", "journal-page",
     "下个月再来时，试着从对岸出发。带一本空白笔记，记下不同时间的光线变化。"),
)


class Drafts(HolyGrail):
    def __init__(self):
        center, side = QWidget(), QWidget()
        super().__init__(title="旅行手记", nav_items=[d[0] for d in _DRAFTS],
                         center=center, side=side, header_actions=["还原", "保存"],
                         footer_note="仅保存在本次预览中")
        self._saved = [d[-1] for d in _DRAFTS]
        self._index = 0
        self.action_buttons[0].clicked.connect(self._revert)
        self.action_buttons[1].set_variant("primary")
        self.action_buttons[1].clicked.connect(self._save)
        for i, button in enumerate(self.nav_buttons):
            button.clicked.connect(lambda checked, x=i: self._select(x))
        self._icons()
        ThemeManager.instance().theme_changed.connect(self._icons)

        body = column(center)
        heading = row()
        self.title = label(center, "", "display", "bold")
        heading.addWidget(self.title)
        heading.addStretch(1)
        self.page = label(center, "", "md", role="secondary")
        heading.addWidget(self.page)
        body.addLayout(heading)
        self.editors = []
        for _, title, _, text in _DRAFTS:
            editor = TextArea(placeholder="开始写作", parent=center)
            editor.setAcceptRichText(False)
            editor.setAccessibleName(title)
            set_font(editor, "title.sm")
            editor.setPlainText(text)
            editor.textChanged.connect(self._update)
            self.editors.append(editor)
            body.addWidget(editor, 1)

        info = column(side, "space.3")
        info.addWidget(label(side, "稿件信息", "title.sm", "semibold"))
        self.words = Statistic(title="正文字符", parent=side)
        info.addWidget(self.words)
        self.paragraphs = label(side, "", "md", role="secondary")
        info.addWidget(self.paragraphs)
        info.addWidget(Rule(side))
        info.addWidget(label(side, "交稿检查", "title.sm", "semibold"))
        self.progress = ProgressBar(show_info=True, parent=side)
        info.addWidget(self.progress)
        self.checks = []
        for i in range(len(_DRAFTS)):
            group = []
            for j, title in enumerate(["核对地名", "检查时间", "通读全文"]):
                check = CheckBox(title, checked=j < 2 - i, parent=side)
                check.toggled.connect(self._update)
                info.addWidget(check)
                group.append(check)
            self.checks.append(group)
        info.addStretch(1)
        self._select(0)

    def _icons(self):
        for button, record in zip(self.nav_buttons, _DRAFTS):
            button.setIcon(icon(record[2], T("space.4"), "text.secondary"))

    def _select(self, index):
        self._index = index
        for i, editor in enumerate(self.editors):
            editor.setVisible(i == index)
            for box in self.checks[i]:
                box.setVisible(i == index)
        self.title.setText(_DRAFTS[index][1])
        self.page.setText(f"{index + 1} / {len(_DRAFTS)}")
        self._update()

    def _revert(self):
        self.editors[self._index].setPlainText(self._saved[self._index])

    def _save(self):
        self._saved[self._index] = self.editors[self._index].toPlainText()
        self._update()

    def _update(self):
        content = self.editors[self._index].toPlainText()
        length = len("".join(content.split()))
        self.words.set_value(length)
        self.paragraphs.setText(f"{sum(bool(s.strip()) for s in content.splitlines())} 个段落")
        checks = self.checks[self._index]
        self.progress.setValue(round(100 * sum(c.isChecked() for c in checks) / len(checks)))
        dirty = self._saved[self._index] != content
        for button in self.action_buttons:
            button.setEnabled(dirty)
        self.set_status(f"{length} 字   ·   " + ("未保存" if dirty else "已保存"))
