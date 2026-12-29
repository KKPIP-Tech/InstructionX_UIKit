# -*- coding: utf-8 -*-
"""图表手册的页内目录。索引和缩略图不持有图表或演示数据。"""

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal, QSignalBlocker
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QMenu, QSizePolicy, QStyledItemDelegate, QStyle, QWidget,
)

from InstructionX_UIKit.components import LineEdit, SegmentedControl, Tree
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import TokenState

from ...manual.primitives import Link, Rule, column, icon, ink, label
from ...manual.showcase import examples
from ..window import SCENES
from .browse import OWNER, TOPICS, search
from .catalog import BY_KEY
from .previews import preview


class _Item(QStyledItemDelegate):
    """可见行直接取主题缩略图。目录保留原生键盘导航与文本语义。"""

    def sizeHint(self, option, index):
        return QSize(T("layout.sidebar.w"), T("space.8"))

    def paint(self, painter, option, index):
        route = index.data(Qt.UserRole)
        folder = not route
        rect = option.rect.adjusted(0, T("space.05"), 0, -T("space.05"))
        active = bool(route and route == self.parent().route)
        focus = bool(option.state & QStyle.State_HasFocus)
        hot = bool(option.state & QStyle.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setClipRect(option.rect)
        if active or hot or focus:
            painter.setPen(QPen(ink("focus"), 1) if focus else Qt.NoPen)
            painter.setBrush(ink("primary.subtle" if active else "bg.muted"))
            radius = T("radius.md")
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radius, radius)
        gap = T("space.2")
        area = rect.adjusted(gap, 0, -gap, 0)
        align = Qt.AlignVCenter | Qt.AlignLeft
        tokens = TokenState.instance()
        tone = "primary" if active else "text.secondary"
        if folder:
            side = T("space.4")
            name = "nav-arrow-down" if self.parent().isExpanded(index) else "nav-arrow-right"
            icon(name, side, tone).paint(painter, area.x(), area.center().y()-side//2, side, side)
            painter.setFont(tokens.font("md", "medium"))
            painter.setPen(ink("text.secondary"))
            painter.drawText(area, Qt.AlignRight | Qt.AlignVCenter, index.data(Qt.UserRole+1))
            area.adjust(side+T("space.1"), 0, -T("space.6"), 0)
        elif route.startswith("atlas/"):
            entry = BY_KEY[route.split("/")[1]]
            image = preview(entry, ThemeManager.instance().effective_mode)
            width = T("space.10")
            box = QRect(area.x(), area.center().y()-width//4, width, width//2)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            if image.isNull():
                painter.setFont(tokens.font("md"))
                painter.setPen(ink("text.secondary"))
                painter.drawText(box, Qt.AlignCenter, f"{entry.number:03d}")
            else:
                painter.drawImage(box, image)
            area.adjust(width+gap, 0, 0, 0)
        else:
            area.adjust(T("space.5"), 0, 0, 0)
        painter.setFont(tokens.font("lg", "semibold" if folder or active else "regular"))
        painter.setPen(ink("primary" if active else "text.primary"))
        text = painter.fontMetrics().elidedText(index.data(), Qt.ElideRight, area.width())
        painter.drawText(area, align, text)
        painter.restore()


class _Tree(Tree):
    def __init__(self, parent):
        super().__init__(indent_lines=False, row_height=T("space.8"), parent=parent)
        self.route = ""
        self.setObjectName("chartDirectory")
        self.setStyleSheet("#chartDirectory { border: none; background: transparent; padding: 0; }")
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setItemsExpandable(True)
        self.setExpandsOnDoubleClick(False)
        self.setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setItemDelegate(_Item(self))
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("按用途浏览图表")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)

    def keyPressEvent(self, event):
        item = self.currentItem()
        if item is not None and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.itemClicked.emit(item, 0)
            return
        super().keyPressEvent(event)


def _groups(mode, query):
    """保留分类顺序。检索时按匹配程度选取回车打开的首项。"""
    if mode == "atlas":
        hits = search(query)
        keys = {e.key for e in hits}
        for topic in TOPICS:
            yield topic.key, topic.title, [
                (e.key, e.title, f"{e.number:03d}    {e.key}\n{e.shape}") for e in topic.entries if e.key in keys
            ]
        return
    words = query.casefold().split()
    if mode == "example":
        entries = examples("charts")
        for group in dict.fromkeys(e.group for e in entries):
            yield group, group, [
                (e.name, e.title, e.label+"\n"+e.summary) for e in entries
                if e.group == group and all(w in f"{e.label} {group} {e.detail}".casefold() for w in words)
            ]
    else:
        yield "scene", "联动工作台", [
            (key, title, guide) for key, (_, title, guide) in SCENES.items()
            if all(w in f"{key} {title} {guide}".casefold() for w in words)
        ]


class Directory(QWidget):
    """固定保留性能演示。切换图表、参数和工作台时只更新索引。"""

    requested = Signal(str)
    filtered = Signal()
    modes = ("atlas", "example", "scene")

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedWidth(T("layout.sidebar.w")-T("space.8"))
        self.groups = {}
        self.items = {}
        self.route = ""
        self.mode = "atlas"
        self._queries = dict.fromkeys(self.modes, "")
        self._last = {"atlas": "line", "example": "line", "scene": "monitor"}
        body = column(self, "space.2")
        head = QHBoxLayout()
        head.setSpacing(T("space.1"))
        self.caption = label(self, "图表目录", "title.sm", "semibold")
        self.count = label(self, "", "md", "medium", "secondary")
        self.categories = Link("分类", parent=self, after="nav-arrow-down", scale="md")
        self.categories.setAccessibleName("跳转到图表分类")
        self.categories.setToolTip("跳转到任一分类并显示第一张图")
        self.menu = QMenu(self.categories)
        for topic in TOPICS:
            action = self.menu.addAction(f"{topic.title}    {len(topic.entries)}")
            action.setData(topic.key)
            action.setCheckable(True)
        self.menu.triggered.connect(self._choose_topic)
        self.categories.clicked.connect(self._topics)
        self.fold = Link("", parent=self, symbol="collapse", pad="space.1")
        self.fold.setAccessibleName("折叠所有分类")
        self.fold.setToolTip("折叠所有分类")
        self.fold.clicked.connect(self._collapse)
        head.addWidget(self.caption)
        head.addWidget(self.count, 1)
        head.addWidget(self.categories)
        head.addWidget(self.fold)
        body.addLayout(head)
        self.tabs = SegmentedControl(["图表", "参数示例", "工作台"], parent=self)
        self.tabs.setAccessibleName("图表目录内容")
        self.tabs.currentChanged.connect(self._switch)
        body.addWidget(self.tabs, 0, Qt.AlignLeft)
        self.search = LineEdit(placeholder="搜索图名、编号或配置项", clearable=True, parent=self)
        self.search.setAccessibleName("搜索当前目录")
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._first)
        body.addWidget(self.search)
        self.tree = _Tree(self)
        self.tree.itemClicked.connect(self._open)
        body.addWidget(self.tree, 1)
        self.empty = QWidget(self)
        empty = column(self.empty)
        empty.addWidget(label(self.empty, "未找到匹配项", "lg", role="secondary"))
        self.reset = Link("清除搜索", parent=self)
        self.reset.clicked.connect(self.search.clear)
        empty.addWidget(self.reset)
        empty.addStretch()
        body.addWidget(self.empty, 1)
        body.addWidget(Rule(self))
        body.addWidget(label(self, "性能演示", "md", "semibold", "secondary"))
        self.massive = Link("巨量数据与实时流", "performance/massive", self, symbol="activity")
        self.wall = Link("16 图同屏", "performance/wall", self, symbol="view-grid")
        for link in (self.massive, self.wall):
            link.setCheckable(True)
            link.requested.connect(self.requested)
            body.addWidget(link)
        self.massive.setToolTip("5 万至 500 万点曲线，支持实时滚动窗口")
        self._filter()

    def _topics(self):
        key = self.route.partition("/")[2]
        current = OWNER.get(key) if self.route.startswith("atlas/") else None
        for action in self.menu.actions():
            action.setChecked(bool(current and action.data() == current.key))
        self.menu.popup(self.categories.mapToGlobal(QPoint(0, self.categories.height())))

    def _choose_topic(self, action):
        self.requested.emit("category/"+action.data())

    def clear_atlas_search(self):
        self._queries["atlas"] = ""
        if self.mode == "atlas":
            self.search.clear()

    def _collapse(self):
        self.tree.collapseAll()
        self.tree.verticalScrollBar().setValue(0)

    def _filter(self, *_):
        self.tree.clear()
        self.items.clear()
        self.groups.clear()
        query = self.search.text().strip()
        self._queries[self.mode] = query
        for key, title, rows in _groups(self.mode, query):
            if not rows:
                continue
            group = self.tree.add_item(title)
            group.setData(0, Qt.UserRole+1, str(len(rows)))
            self.groups[key] = group
            for name, caption, info in rows:
                route = f"{self.mode}/{name}"
                item = self.tree.add_item(caption, parent=group)
                item.setData(0, Qt.UserRole, route)
                item.setToolTip(0, info)
                self.items[route] = item
            group.setExpanded(bool(query) or self.mode == "scene")
        self.count.setText(f"{len(self.items)} 项")
        self.tree.setVisible(bool(self.items))
        self.empty.setVisible(not self.items)
        self.categories.setVisible(self.mode == "atlas")
        self.fold.setVisible(self.mode != "scene" and bool(self.items))
        self._highlight(not query)
        if query:
            self.tree.verticalScrollBar().setValue(0)
        self.filtered.emit()

    def _highlight(self, scroll):
        self.tree.route = self.route
        item = self.items.get(self.route)
        if item is not None:
            item.parent().setExpanded(True)
            if scroll:
                self.tree.setCurrentItem(item)
                group = item.parent()
                if group.indexOfChild(item) == 0:
                    self.tree.scrollToItem(group, QAbstractItemView.PositionAtTop)
                else:
                    self.tree.scrollToItem(item)
        self.tree.viewport().update()
        for link in (self.massive, self.wall):
            link.tone = "text.secondary"
            link.setChecked(link.target == self.route)

    def _open(self, item, _column):
        route = item.data(0, Qt.UserRole)
        if route:
            self.requested.emit(route)
        else:
            item.setExpanded(not item.isExpanded())

    def _first(self):
        if not self.items:
            return
        if self.mode == "atlas":
            self.requested.emit("atlas/"+search(self.search.text())[0].key)
        else:
            self.requested.emit(next(iter(self.items)))

    def sample_for(self, key):
        if key == "calendar":
            return "calendar" if self._last["example"] == "calendar" else "calendarHeatmap"
        return key

    def _switch(self, index):
        mode = self.modes[index]
        name = self._last[mode]
        if mode == "example" and self.route.startswith("atlas/") and self.route[6:] in self.forms:
            name = self.sample_for(self.route[6:])
        if mode == "atlas" and self.route.startswith("example/") and self.route != "example/all":
            name = self.route[8:] if self.route[8:] in BY_KEY else "calendar"
        self.requested.emit(mode+"/"+name)

    @property
    def forms(self):
        return {entry.name for entry in examples("charts")}

    def select(self, route):
        self.route = route
        mode, _, key = route.partition("/")
        if mode in self.modes:
            if route != "example/all":
                self._last[mode] = key
            if mode != self.mode or route not in self.items:
                self.mode = mode
                index = self.modes.index(mode)
                self.tabs.set_current(index, animate=False, emit=False)
                self.caption.setText(("图表目录", "参数示例", "工作台")[index])
                self.search.setPlaceholderText(("搜索图名、编号或配置项", "搜索图名或参数", "搜索工作台")[index])
                with QSignalBlocker(self.search):
                    self.search.setText(self._queries[mode])
                self._filter()
                if route not in self.items and self.search.text():
                    self.search.clear()
        self._highlight(True)

    @property
    def matches(self):
        if self.mode != "atlas" or not self.route.startswith("atlas/"):
            return ()
        if self.search.text().strip():
            return search(self.search.text())
        return OWNER[self.route[6:]].entries
