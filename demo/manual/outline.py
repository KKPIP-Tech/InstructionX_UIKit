# -*- coding: utf-8 -*-
"""当前文章的章节目录。宽屏常驻，画布和窄屏使用相同条目的弹出菜单。"""

from PySide6.QtCore import QObject, QPoint, Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QScrollArea

from InstructionX_UIKit.theme import T

from .primitives import Link, Paper, Rule, column, label


class Outline(Paper):
    """只跟踪当前滚动条。翻页后断开旧连接，离屏页面不参与计算。"""

    def __init__(self, parent, toggle):
        super().__init__(parent)
        self._toggle = toggle
        self._menu = QMenu(toggle)
        self._menu.triggered.connect(self._choose)
        self._toggle.clicked.connect(self._popup)
        self._toggle.hide()
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, T("space.7"), 0, T("space.6"))
        self._layout.setSpacing(T("space.3"))
        self._layout.addWidget(Rule(self, vertical=True))
        self._area = QScrollArea(self)
        self._area.setFrameShape(QFrame.NoFrame)
        self._area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._area.setWidgetResizable(True)
        self._layout.addWidget(self._area)
        self._host = Paper(self._area)
        self._area.setWidget(self._host)
        self._links = column(self._host, "space.1")
        self._links.setContentsMargins(0, 0, T("space.3"), 0)
        title = label(self._host, "本页内容", "lg", "semibold")
        title.setContentsMargins(T("space.2"), 0, 0, T("space.2"))
        self._links.addWidget(title)
        self._links.addStretch()
        self.setFixedWidth(T("layout.sidebar.w") - T("space.12"))
        self.setAccessibleName("本页内容")
        self._buttons = []
        self._actions = []
        self._connections = []
        self._anchors = []
        self._article = self._page = None
        self._line = -1
        self._requested = None
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._sync)
        self.hide()

    def bind(self, page):
        article = getattr(page, "article", None)
        entries = list(getattr(article or page, "anchors", ()))
        viewport = article.page if article else page
        if self._page is viewport and entries == self._anchors:
            return
        self._timer.stop()
        for connection in self._connections:
            QObject.disconnect(connection)
        self._connections.clear()
        self._article = article
        self._page = viewport
        self._requested = None
        self._anchors = entries
        self._line = -1
        self._menu.clear()
        self._actions.clear()
        # 复用短列表，避免快速翻页时大量创建和销毁按钮。
        for index, (caption, _) in enumerate(entries):
            if len(self._buttons) <= index:
                link = Link("", parent=self._host, tone="text.secondary", scale="md",
                            pad="space.2", height="space.8")
                link.setCheckable(True)
                link.requested.connect(self.jump)
                self._buttons.append(link)
                self._links.insertWidget(index + 1, link)
            link = self._buttons[index]
            link.target = caption
            link.setText(caption)
            link.setAccessibleName(caption)
            link.setToolTip(caption)
            link.setChecked(False)
            link.show()
            action = self._menu.addAction(caption.replace("&", "&&"))
            action.setData(caption)
            action.setCheckable(True)
            self._actions.append(action)
        for link in self._buttons[len(entries):]:
            link.hide()
        if len(entries) > 1:
            scroll = self._page.verticalScrollBar()
            self._connections.append(scroll.valueChanged.connect(self._moved))
            self._connections.append(scroll.rangeChanged.connect(self._schedule))
            if article:
                self._connections.append(article.positioned.connect(self._mark))
            self._schedule()

    def adapt(self, available):
        has_content = len(self._anchors) > 1
        persistent = has_content and available >= T("breakpoint.xl") - T("layout.sidebar.w")
        if persistent and self._article:
            group = self._article.topic.group
            requires_width = group in {"desktop", "charts", "blueprint", "code_editor",
                                       "layouts", "anim_property", "anim_painted"}
            minimum = self._article.root.minimumSizeHint().width()
            persistent = (not requires_width and
                          available - self.width() >= minimum + T("space.8"))
        self.setVisible(persistent)
        self._toggle.setVisible(has_content and not persistent)

    def _popup(self):
        self._sync()
        self._menu.popup(self._toggle.mapToGlobal(QPoint(0, self._toggle.height())))

    def _choose(self, action):
        self.jump(action.data())

    def jump(self, caption):
        if self._article:
            self._article.jump(caption)
        else:
            for name, target in self._anchors:
                if name == caption:
                    y = target.mapTo(self._page.widget(), QPoint()).y()
                    position = 0 if caption == "概览" else max(0, y - T("space.7"))
                    self._page.verticalScrollBar().setValue(position)
                    self._mark(target)
                    break
        self._line = -1
        self._schedule()

    def _mark(self, widget):
        # 末尾多个章节的起点可能都被滚动范围钳在同一位置。
        # 记下实际请求的章节，手动移开后再按视口推断。
        for index, (_, section) in enumerate(self._anchors):
            if section is widget or section.isAncestorOf(widget):
                self._requested = index, self._page.verticalScrollBar().value()
                self._schedule()
                break

    def _moved(self, value):
        if self._requested:
            index, previous = self._requested
            # 筛选后布局常分几轮收缩。Qt 会自动把当前位置钳到新范围。
            limit = self._page.verticalScrollBar().maximum()
            self._requested = (index, value) if value == min(limit, previous) else None
        self._schedule()

    def _schedule(self, *_):
        if not self._timer.isActive():
            self._timer.start(0)

    def _sync(self):
        if not self._anchors:
            return
        bar = self._page.verticalScrollBar()
        position = bar.value() + T("space.8")
        if self._requested:
            index = self._requested[0]
        elif bar.maximum() and bar.value() == bar.maximum():
            index = len(self._anchors) - 1
        else:
            index = 0
            root = self._page.widget()
            for i, (_, target) in enumerate(self._anchors):
                if target.mapTo(root, QPoint()).y() <= position:
                    index = i
        if index != self._line:
            self._line = index
            for i, action in enumerate(self._actions):
                action.setChecked(i == index)
                self._buttons[i].setChecked(i == index)
            self._area.ensureWidgetVisible(self._buttons[index], 0, T("space.6"))
