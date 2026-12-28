# -*- coding: utf-8 -*-
"""为每个示例追加教程、可运行代码和接口。保留原页面、滚动条与生命周期。"""

from PySide6.QtCore import QObject, QPoint, QTimer, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QWidget

from InstructionX_UIKit.theme import T, set_property

from .api_panel import ReferencePanel
from .catalog import groups, related, topics
from .code import CodeSample
from .examples import lessons
from .primitives import Link, Rule, column, label
from .reference import targets
from .showcase import examples


class Article(QObject):
    """绑定现有的交互页。只需要接口摘要时无需再开第二个页面。"""

    navigate_requested = Signal(str)
    positioned = Signal(QWidget)

    def __init__(self, page, key):
        super().__init__(page)
        self.key = key
        self.topic = topics()[key]
        self.lesson = lessons()[key]
        self.page = page
        self.editor = None
        self.root = page.widget()
        self.layout = self.root.layout()
        self.anchors = []
        self.api = None
        self._reading = None
        self._restore_y = None
        self._target = None
        self._jump = QTimer(self, singleShot=True)
        self._jump.timeout.connect(self._position)
        self._sections = [self.layout.itemAt(i).widget() for i in range(1, self.layout.count())
                          if self.layout.itemAt(i).widget() is not None]
        self._make_head()
        self._make_lesson()
        self._make_links()
        self.layout.addStretch(1)
        self.chooser = None
        if entries := examples(key):
            from .focus import Chooser
            self.chooser = Chooser(self, entries)

    def _make_head(self):
        existing = self.layout.takeAt(0).widget()
        description = existing.findChildren(QLabel)
        text = getattr(description[-1], "_source", "") if description else ""
        existing.hide()
        existing.deleteLater()
        # 移除原来位于正文末尾的伸缩项。教程和接口必须紧跟交互示例。
        if self.layout.itemAt(self.layout.count() - 1).spacerItem() is not None:
            self.layout.takeAt(self.layout.count() - 1)
        wide = self.topic.wide
        pad = T("layout.page.pad") if wide else T("space.6")
        self.layout.setContentsMargins(pad, pad, pad, T("space.12"))
        self.layout.setSpacing(T("space.4"))
        set_property(self.root, "role", "plain")
        header = QWidget(self.root)
        lead = column(header, "space.2")
        line = QHBoxLayout()
        line.setSpacing(T("layout.gutter"))
        title = self.topic.name or self.topic.title
        heading = label(header, title, "display" if wide else "hero", "bold")
        line.addWidget(heading)
        if title != self.topic.title:
            line.addWidget(label(header, self.topic.title, "title.sm", "medium", "secondary"))
        line.addStretch(1)
        self.tools = QHBoxLayout()
        self.tools.setSpacing(T("space.1"))
        line.addLayout(self.tools)
        lead.addLayout(line)
        lead.addWidget(label(header, text or self.lesson.summary, "lg", role="secondary", wrap=True))
        self.layout.insertWidget(0, header)
        self.anchors.append(("概览", header))
        self._head = header
        captions = set()
        for index, section in enumerate(self._sections):
            title = getattr(section, "section_title", "").strip()
            if not title and index:
                continue
            caption = title.split("（", 1)[0] or "交互示例"
            if caption in captions:
                caption = title
                if caption in captions:
                    continue
            captions.add(caption)
            self.anchors.append((caption, section))

    def _make_lesson(self):
        first = self.layout.count()
        self.layout.addSpacing(T("space.1"))
        self.layout.addWidget(Rule(self.root))
        heading = label(self.root, "使用方法", "title.lg", "semibold")
        self.layout.addWidget(heading)
        self.anchors.append(("使用方法", heading))
        self._code_link = self._tool("查看代码", "使用方法", "code")
        self.layout.addWidget(label(self.root, self.lesson.summary, "lg", wrap=True))
        self.sample = CodeSample(self.root, self.lesson, name=self.topic.label)
        self.layout.addWidget(self.sample)
        self.layout.addWidget(label(self.root, self.lesson.action, "lg", role="secondary", wrap=True))
        self.layout.addWidget(label(self.root, self.lesson.note, "lg", role="secondary", wrap=True))
        self._intro_widgets = [self.layout.itemAt(i).widget() for i in range(first, self.layout.count())
                               if self.layout.itemAt(i).widget() is not None]
        if targets(self.key):
            self.api = ReferencePanel(self.key, self.root)
            self.api.located.connect(self.scroll_to)
            self.layout.addWidget(self.api)
            self.anchors.append(("接口参考", self.api))
            self._tool("接口参考", "接口参考", "list")

    def _tool(self, caption, anchor, symbol):
        link = Link(caption, anchor, self._head, symbol=symbol, scale="md")
        link.requested.connect(self.jump)
        self.tools.addWidget(link)
        return link

    def _make_links(self):
        self.layout.addWidget(Rule(self.root))
        title = label(self.root, "相关条目", "title.lg", "semibold")
        self.anchors.append(("相关条目", title))
        self.layout.addWidget(title)
        for item in related(self.key):
            link = Link(item.label, item.key, self.root, after="nav-arrow-right")
            link.setToolTip(item.summary)
            link.requested.connect(self.navigate_requested)
            self.layout.addWidget(link, 0, Qt.AlignLeft)
        self.layout.addWidget(Rule(self.root))
        group = groups()[self.topic.group]
        index = group.topics.index(self.topic)
        footer = QHBoxLayout()
        if index > 0:
            prev = group.topics[index - 1]
            link = Link(prev.label, prev.key, self.root, symbol="arrow-left")
            link.setAccessibleName("上一条 " + prev.label)
            link.requested.connect(self.navigate_requested)
            footer.addWidget(link)
        footer.addStretch(1)
        link = Link(group.title, group.route, self.root, symbol=group.icon, tone="text.secondary")
        link.requested.connect(self.navigate_requested)
        footer.addWidget(link)
        footer.addStretch(1)
        if index + 1 < len(group.topics):
            nxt = group.topics[index + 1]
            link = Link(nxt.label, nxt.key, self.root, after="arrow-right")
            link.setAccessibleName("下一条 " + nxt.label)
            link.requested.connect(self.navigate_requested)
            footer.addWidget(link)
        self.layout.addLayout(footer)

    def scroll_to(self, widget):
        if prepare := getattr(widget, "prepare_example", None):
            prepare()
        self._restore_y = None
        if self.editor is not None:
            self.editor.section_switch.set_current(2, animate=False)
        self._target = widget
        self.layout.activate()
        self._position()
        self._jump.start(0)

    def _position(self):
        from shiboken6 import isValid
        if self._restore_y is not None:
            self.page.verticalScrollBar().setValue(self._restore_y)
            self._restore_y = None
            return
        if self._target is not None and isValid(self._target) and self.root.isAncestorOf(self._target):
            y = self._target.mapTo(self.root, QPoint()).y()
            position = 0 if self._target is self._head else max(0, y - T("layout.page.pad"))
            self.page.verticalScrollBar().setValue(position)
            self.positioned.emit(self._target)

    def locate(self, location):
        if self.chooser and not location.startswith("example/"):
            owner = location.removeprefix("api/").partition(".")[0]
            self.chooser.display(owner if owner in self.chooser.entries else "")
        if not location:
            if self._reading is not None:
                position, tab, state = self._reading
                self._reading = None
                if state is not None and self.api.state() != state:
                    self.api.restore(state)
                if tab is not None:
                    self.editor.section_switch.set_current(tab, animate=False)
                self._target = None
                self.layout.activate()
                self.page.verticalScrollBar().setValue(position)
                self._restore_y = position
                self._jump.start(0)
            return True
        if self._reading is None:
            self._reading = (self.page.verticalScrollBar().value(),
                             self.editor.section_switch.current() if self.editor else None,
                             self.api.state() if self.api else None)
        kind, _, name = location.partition("/")
        if self.key=="charts" and kind=="atlas":
            from ..chart_lab.atlas.catalog import BY_KEY
            from ..chart_lab.window import Launchers
            if name not in BY_KEY:
                return False
            for section in self._sections:
                launcher = section.findChild(Launchers)
                if launcher:
                    self.scroll_to(section)
                    launcher.show_entry(name)
                    return True
            return False
        if kind == "instrument":
            for section in self._sections:
                if getattr(section, "instrument_anchor", None) == name:
                    self.scroll_to(section)
                    return True
            return False
        if kind == "example" and self.chooser:
            return self.chooser.display(name)
        if kind == "api" and self.api is not None:
            return self.api.reveal(name)
        if kind == "section":
            return self.jump(name)
        return False

    def jump(self, caption):
        if self.editor is not None and caption == "节点编辑":
            self.editor.section_switch.set_current(0)
            return True
        for title, target in self.anchors:
            if title == caption:
                self.scroll_to(target)
                return True
        return False


def attach(page, key):
    """保留原厂构造的示例对象与 Qt 输入链路。"""
    if key == "blueprint":
        # 两个画布的页签索引保持固定。教程使用自己的滚动区，编辑时保留整块视口。
        from ..pages.common import make_page
        tutorial = make_page("BlueprintCanvas", lessons()[key].summary, [])
        page.sections.addWidget(tutorial)
        page.section_switch.set_items(["节点编辑", "命名空间", "代码与接口"], emit=False)
        page.article = Article(tutorial, key)
        page.article._tool("返回画布", "节点编辑", "network")
        page.article.editor = page
    elif key in lessons() and isinstance(page, QScrollArea):
        page.article = Article(page, key)
    return page
