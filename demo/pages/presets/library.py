# -*- coding: utf-8 -*-
"""把顶栏的菜单、搜索和账号连接到同一份本地文档。"""

from PySide6.QtWidgets import QWidget

from InstructionX_UIKit.components import Button, Empty, IconButton
from InstructionX_UIKit.layouts import TopNavBar
from InstructionX_UIKit.theme import T, ThemeManager

from ...brand import BrandMark
from ...manual.primitives import Rule, column, icon, label
from .common import Panel, Symbol, row

_DOCS = (
    ("界面设计指南", "设计", "林澄", "今天", "palette", "primary",
     "标题说明这页能做什么。把主要操作放在最显眼的位置，次要操作与说明放在一起。"),
    ("图表数据接入", "工程", "周楚", "昨天", "stats-report", "success",
     "先约定字段的名称、单位和空值策略。批量追加采样点时保留原始索引，以便定位异常。"),
    ("交互走查记录", "设计", "顾言", "周二", "view-columns-3", "warning",
     "逐项检查键盘焦点、禁用状态和空结果。切到窄屏后再走一次核心操作。"),
    ("桌面发布清单", "工程", "林澄", "周一", "multiple-pages", "primary",
     "核对构建产物与说明，在不同缩放比例下启动程序，并验证设置能跨会话保存。"),
    ("接口命名约定", "工程", "周楚", "上周", "book", "success",
     "先说明动作，再说明对象。查询保持只读，变更通过独立信号通知依赖它的界面。"),
)


class _Document(QWidget):
    def __init__(self, parent, record, saved):
        super().__init__(parent)
        name, self.category, self.author, when, symbol, tone, detail = record
        self.words = " ".join(record[:3]).casefold()
        body = column(self, "space.2")
        line = row("space.3")
        line.addWidget(Symbol(self, symbol, tone))
        heading = column(None, "space.05")
        heading.addWidget(label(self, name, "title.sm", "semibold"))
        self.meta = label(self, f"{self.category}   ·   {self.author}   ·   {when}",
                          "sm", role="secondary")
        heading.addWidget(self.meta)
        line.addLayout(heading, 3)
        self.info = []
        for text in (self.category, self.author, when):
            item = label(self, text, "md", role="secondary")
            self.info.append(item)
            line.addWidget(item, 1)
        self.save = IconButton(parent=self)
        self.save.setCheckable(True)
        self.save.setChecked(saved)
        self.save.setAccessibleName(f"收藏{name}")
        self.save.toggled.connect(self._refresh)
        line.addWidget(self.save)
        self.open = Button("查看", variant="text", parent=self)
        self.open.setAccessibleName(f"查看{name}")
        self.open.setCheckable(True)
        line.addWidget(self.open)
        body.addLayout(line)
        self.details = label(self, detail, "lg", role="secondary", wrap=True)
        self.details.hide()
        body.addWidget(self.details)
        self.open.toggled.connect(self._expand)
        ThemeManager.instance().theme_changed.connect(self._refresh)
        self._refresh()

    def set_wide(self, wide):
        self.meta.setVisible(not wide)
        for item in self.info:
            item.setVisible(wide)

    def _expand(self, expanded):
        self.details.setVisible(expanded)
        self.open.setText("收起" if expanded else "查看")

    def _refresh(self):
        saved = self.save.isChecked()
        self.save.set_icon(icon("bookmark-solid" if saved else "bookmark", T("space.4"),
                                "primary" if saved else "text.secondary"))
        self.save.setToolTip("取消收藏" if saved else "收藏")


class Library(TopNavBar):
    """筛选、展开和收藏只影响当前示例，收窄后仍能清除搜索条件。"""

    def __init__(self):
        page = QWidget()
        page.setProperty("role", "plain")
        super().__init__(brand="知识库", menu_items=["全部", "设计", "工程", "收藏"],
                         search_placeholder="查找文档或作者", user_text="林", cards=[page])
        self.set_brand_widget(BrandMark())
        self.user_button.setAccessibleName("只看林澄的文档")
        self.user_button.setToolTip("只看林澄的文档")
        self.user_button.setCheckable(True)
        self.user_button.toggled.connect(self._filter)
        body = column(page)
        head = row()
        self.heading = label(page, "团队文档", "title.lg", "bold")
        head.addWidget(self.heading)
        self.count = label(page, "", "md", role="secondary")
        head.addWidget(self.count)
        head.addStretch(1)
        self.reset = Button("清除筛选", variant="link", parent=page)
        self.reset.clicked.connect(self._reset)
        head.addWidget(self.reset)
        body.addLayout(head)
        self.listing = Panel(page, gap="space.3")
        body.addWidget(self.listing)
        self.records = []
        self._columns = QWidget(self.listing)
        header = row("space.3")
        self._columns.setLayout(header)
        def reserve(width):
            spacer = QWidget(self._columns)
            spacer.setFixedSize(width, 0)
            header.addWidget(spacer)

        reserve(T("space.10"))
        for title, units in (("文档名称", 3), ("类别", 1), ("作者", 1), ("最近修改", 1)):
            header.addWidget(label(self._columns, title, "sm", "medium", "secondary"), units)
        self.listing.body.addWidget(self._columns)
        for i, record in enumerate(_DOCS):
            doc = _Document(self.listing, record, i in (0, 3))
            doc.rule = Rule(self.listing)
            self.listing.body.addWidget(doc.rule)
            self.listing.body.addWidget(doc)
            doc.save.toggled.connect(self._filter)
            self.records.append(doc)
        actions = self.records[0]
        reserve(T("layout.control.h.md"))
        reserve(actions.open.sizeHint().width())
        self.empty = Empty("试试别的关键词，或者清除筛选条件。", title="未找到文档", parent=page)
        body.addWidget(self.empty)
        body.addStretch(1)
        for button in self.menu_buttons:
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.clicked.connect(self._filter)
        self.menu_buttons[0].setChecked(True)
        self.search_field.textChanged.connect(self._filter)
        self._filter()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        wide = self.width() >= T("breakpoint.md")
        self._columns.setVisible(wide)
        for record in self.records:
            record.set_wide(wide)

    def _reset(self):
        self.search_field.clear()
        self.user_button.setChecked(False)
        self.menu_buttons[0].click()

    def _filter(self):
        active = next((btn for btn in self.menu_buttons if btn.isChecked()), self.menu_buttons[0])
        for btn in self.menu_buttons:
            btn.set_variant("link" if btn is active else "text")
        category = active.text()
        me = self.user_button.isChecked()
        query = self.search_field.text().strip().casefold()
        self.heading.setText("我的文档" if me else "团队文档")
        self.reset.setVisible(me or category != "全部" or bool(query))
        total = 0
        for record in self.records:
            match = category in ("全部", record.category) or (
                category == "收藏" and record.save.isChecked())
            show = match and (not me or record.author == "林澄") and query in record.words
            record.setVisible(show)
            record.rule.setVisible(show and total > 0)
            total += int(show)
        self.count.setText(f"{category}  /  {total} 篇")
        self.listing.setVisible(total > 0)
        self.empty.setVisible(total == 0)
