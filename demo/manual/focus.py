# -*- coding: utf-8 -*-
"""在总览和单项讲解间切换。代码从当前表单值生成，运行预览直接使用原生演示卡。"""

from PySide6.QtCore import QObject, QSignalBlocker, Qt
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from InstructionX_UIKit.components import ComboBox
from InstructionX_UIKit.theme import T

from ..pages.playground import ResponsiveCardGrid
from .code import CodeSample
from .primitives import Link, column, label


class _ExampleCode(QWidget):
    """跟随参数更新的只读代码，按需显示单独运行所需的初始化部分。"""

    def __init__(self, parent):
        super().__init__(parent)
        body = column(self, "space.2")
        self.summary = label(self, "", "lg", wrap=True)
        body.addWidget(self.summary)
        self.code = CodeSample(self, "", title="Python · 当前参数")
        body.addWidget(self.code)
        self.full = Link("完整脚本", parent=self, scale="md")
        self.full.setCheckable(True)
        self.full.toggled.connect(self.refresh)
        tools = self.code.tools
        tools.insertWidget(tools.indexOf(self.code.copy), self.full)
        body.addStretch(1)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.entry = self.card = None
        self._connection = None
        self.hide()

    def bind(self, entry, card):
        if self._connection:
            QObject.disconnect(self._connection)
            self._connection = None
        self.card = card
        self.entry = entry
        if entry:
            self.summary.setText(entry.summary)
            if card is not None:
                form = card.panel.form if hasattr(card, "panel") else card.form
                self._connection = form.changed.connect(self.refresh)
            self.refresh()

    def refresh(self, *_):
        if self.entry:
            full = self.full.isChecked()
            self.full.setText("核心代码" if full else "完整脚本")
            self.full.setAccessibleName("查看" + self.full.text())
            mode = "核心代码" if self.entry.key == "basic_widgets" else "当前参数"
            self.code.set_literal(self.entry.source(self.card, full),
                                  title="Python · 完整脚本" if full else "Python · " + mode)


class Chooser(QWidget):
    """单项与画廊共用一份控件。返回画廊不会重置滑块、文本或绘图状态。"""

    def __init__(self, article, examples):
        super().__init__(article.root)
        self.article = article
        self.entries = {entry.name: entry for entry in examples}
        self._targets = {}
        self._codes = {}
        self._current = None
        self._normal = article.anchors.copy()
        self._buttons = {}
        self._register(examples)
        self._setup(examples)
        self._make_notes()
        if article.key == "charts":
            cards = self._targets[examples[0].name][0]
            article.layout.insertWidget(article.layout.indexOf(cards), self)
            article.page.gallery.set_parameters_target(self)
        else:
            article.layout.insertWidget(1, self)

    def _register(self, examples):
        if self.article.key == "basic_widgets":
            from .native_examples import section_index
            for entry in examples:
                section = self.article._sections[section_index(entry.group)]
                self._targets[entry.name] = (section, None, None)
            return
        cards = []
        for box in self.article._sections:
            for grid in box.findChildren(ResponsiveCardGrid):
                cards.extend((box, grid, card) for card in grid.cards)
            if hasattr(box, "card") and hasattr(box.card, "panel"):
                # 综合图已有响应式参数区，在原有控制面板下方补充代码。
                cards.append((box, None, box.card))
        for entry, (box, grid, card) in zip(examples, cards, strict=True):
            self._targets[entry.name] = (box, grid, card)
            link = Link("查看用法", entry.route, card, symbol="code", scale="md")
            link.setAccessibleName("查看用法 " + entry.label)
            link.requested.connect(self.article.navigate_requested)
            if hasattr(card, "action_row"):
                card.action_row.insertWidget(0, link)
            else:
                card.layout().insertWidget(card.layout().count() - 1, link, 0, Qt.AlignLeft)
            self._buttons[entry.name] = link

    def _setup(self, examples):
        tools = QHBoxLayout(self)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(T("layout.gutter"))
        self.choices = ComboBox(parent=self)
        self.choices.setAccessibleName("选择单个示例")
        title = "参数演示" if self.article.key == "charts" else "全部示例"
        self.choices.addItem(f"{title}（{len(examples)}）", self.article.key)
        for entry in examples:
            self.choices.addItem(entry.label, entry.route)
        self.choices.setMinimumWidth(T("layout.sidebar.w") + T("space.10"))
        self.choices.activated.connect(self._select)
        tools.addWidget(self.choices)
        self.previous = Link("上一个", parent=self, symbol="arrow-left", scale="md")
        self.next = Link("下一个", parent=self, after="arrow-right", scale="md")
        back = "返回图鉴" if self.article.key == "charts" else "返回全部示例"
        self.all = Link(back, self.article.key, self, symbol="view-grid", scale="md")
        for button in (self.previous, self.next, self.all):
            button.requested.connect(self.article.navigate_requested)
            tools.addWidget(button)
            button.hide()
        tools.addStretch(1)
        route = "group/" + self.article.topic.group
        if self.article.key == "charts":
            route += "#examples/charts"
        self.index = Link("按用途查找", route, self,
                          after="nav-arrow-right", scale="md")
        self.index.requested.connect(self.article.navigate_requested)
        tools.addWidget(self.index)

    def _make_notes(self):
        self.notes = QWidget(self.article.root)
        block = column(self.notes)
        block.addWidget(label(self.notes, "参数与行为", "title.lg", "semibold"))
        self.signature = CodeSample(self.notes, "", title="声明")
        block.addWidget(self.signature)
        self.detail = label(self.notes, "", "lg", role="secondary", wrap=True)
        block.addWidget(self.detail)
        self.notes.hide()
        self.article.layout.insertWidget(len(self.article._sections) + 1, self.notes)

    def _select(self, index):
        if index >= 0:
            self.article.navigate_requested.emit(self.choices.itemData(index))

    def display(self, name=""):
        entry = self.entries.get(name)
        article = self.article
        if name and entry is None:
            return False
        if self._current == entry:
            if entry:
                article.scroll_to(article._head if article.key == "basic_widgets" else self)
            return True
        if self._current:
            old, grid, _ = self._targets[self._current.name]
            if self.article.key == "basic_widgets":
                old.focus_example()
            self._codes[grid].bind(None, None)
            if grid is None:
                self._codes[grid].hide()
            elif not entry or self._targets[name][1] is not grid:
                grid.focus_card()
            if self._current.name in self._buttons:
                self._buttons[self._current.name].show()
        self._current = entry
        if article.key in {"anim_property", "anim_painted"}:
            article.api.show_owner(name)
        index = list(self.entries).index(name) + 1 if entry else 0
        with QSignalBlocker(self.choices):
            self.choices.setCurrentIndex(index)
        for link in (self.previous, self.next, self.all):
            link.setVisible(entry is not None)
        self.notes.setVisible(bool(entry and entry.detail))
        for widget in article._intro_widgets:
            widget.setVisible(entry is None)
        article._code_link.target = "当前代码" if entry else "使用方法"
        article.anchors[:] = self._normal
        if not entry:
            for section in article._sections:
                section.show()
            if article.key == "charts":
                article.scroll_to(article._head)
            return True
        self.previous.setEnabled(index > 1)
        self.next.setEnabled(index + 1 < self.choices.count())
        self.previous.target = self.choices.itemData(index - 1) or ""
        self.next.target = self.choices.itemData(index + 1) or ""
        box, grid, card = self._targets[name]
        if article.key == "basic_widgets":
            box.focus_example(entry)
        if name in self._buttons:
            self._buttons[name].hide()
        for section in article._sections:
            section.setVisible(section is box)
        if card is None and grid not in self._codes:
            self._codes[grid] = _ExampleCode(article.root)
            article.layout.insertWidget(article.layout.indexOf(self.notes), self._codes[grid])
        elif grid not in self._codes:
            self._codes[grid] = _ExampleCode(grid or box)
            if grid is None:
                box.layout().addWidget(self._codes[grid])
        companion = self._codes[grid]
        companion.bind(entry, card)
        if grid is None:
            companion.show()
        else:
            grid.focus_card(card, companion)
        if entry.detail:
            self.signature.set_literal(entry.signature, title=entry.label)
            self.detail.setText(entry.detail)
        current = [(name, widget) for name, widget in self._normal
                   if widget not in article._sections and widget not in article._intro_widgets]
        current[1:1] = [(entry.label, self), ("当前代码", companion)]
        if entry.detail:
            current.insert(3, ("参数与行为", self.notes))
        article.anchors[:] = current
        article.scroll_to(article._head if article.key == "basic_widgets" else self)
        return True
