# -*- coding: utf-8 -*-
"""在手册正文中阅读选中的图表，沿用独立窗口的交互、配置、脚本和销毁流程。"""

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from InstructionX_UIKit.theme import T
from ...manual.primitives import Link, column, label
from ..window import Launchers
from .browse import BY_TOPIC, OWNER
from .catalog import BY_KEY


class Reader(QWidget):
    def __init__(self, article):
        super().__init__(article.root)
        self.article = article
        self.gallery = article.page.gallery
        self.launcher = article.page.findChild(Launchers)
        self.panel = None
        self._inline = False
        self.hide()
        layout = column(self,"space.2")
        head = QHBoxLayout()
        head.setSpacing(T("layout.inline.gap"))
        self.back = Link("返回图鉴","charts",self,symbol="view-grid",scale="md")
        self.group = label(self,"","md",role="secondary")
        self.position = label(self,"","md",role="secondary")
        self.previous = Link("上一项",parent=self,symbol="arrow-left",scale="md")
        self.next = Link("下一项",parent=self,after="arrow-right",scale="md")
        self.parameters = Link("调节参数",parent=self,symbol="settings",scale="md")
        self.expand = Link("独立窗口",parent=self,after="nav-arrow-right",scale="md")
        self.expand.clicked.connect(self._expand)
        for b in (self.back,self.previous,self.next,self.parameters):
            b.requested.connect(article.navigate_requested)
        for b in (self.back,self.group,self.position,self.previous,self.next):
            head.addWidget(b)
        head.addStretch(1)
        head.addWidget(self.parameters)
        head.addWidget(self.expand)
        layout.addLayout(head)
        article.layout.insertWidget(article.layout.indexOf(self.gallery),self)
        self.gallery.navigator = self
        article.page.viewport().installEventFilter(self)

    def request(self, name):
        self._inline = True
        try:
            self.article.navigate_requested.emit("charts#atlas/"+name)
        finally:
            self._inline = False

    def _expand(self):
        if self.panel:
            self.launcher.show_entry(self.panel.entry.key)

    def _fit(self):
        if self.panel:
            height = self.article.page.viewport().height()-self.back.height()-T("space.12")
            self.panel.setFixedHeight(max(T("breakpoint.sm")-T("space.12"),
                                          min(T("breakpoint.lg"),height)))

    def eventFilter(self, watched, event):
        if event.type()==QEvent.Resize:
            self._fit()
        return super().eventFilter(watched,event)

    def leave(self):
        if self.panel is None:
            return
        panel, self.panel = self.panel, None
        self.hide()
        panel.close()
        self.layout().removeWidget(panel)
        panel.deleteLater()
        self.gallery.show()
        self._anchor(self.gallery)

    def _anchor(self, target):
        for i,(name,widget) in enumerate(self.article.anchors):
            if widget is self.gallery or widget is self:
                self.article.anchors[i] = (name,target)
                break

    def locate(self, kind, name):
        if kind=="category":
            if name not in BY_TOPIC:
                return False
            self.gallery.clear()
            self.gallery.choose_topic(name)
            self.article.scroll_to(self.gallery)
            return True
        if name not in BY_KEY:
            return False
        entry = BY_KEY[name]
        topic = OWNER[name]
        matches = self.gallery.matches
        if entry not in matches or not self.gallery.topic and not self.gallery.search.text():
            matches = topic.entries
        index = matches.index(entry)
        # 已经从旧入口打开的独立窗口继续响应外部定位。手册内点击始终留在正文。
        if self.launcher.atlas is not None and self.panel is None and not self._inline:
            self.launcher.show_entry(name)
            return True
        self.group.setText(topic.title)
        self.position.setText(f"{index+1} / {len(matches)}")
        for offset, button in ((-1,self.previous),(1,self.next)):
            j = index+offset
            valid = 0<=j<len(matches)
            button.setEnabled(valid)
            button.target = "charts#atlas/"+matches[j].key if valid else ""
            button.setToolTip(matches[j].title if valid else "")
        self.parameters.setVisible(name in self.article.chooser.entries)
        self.parameters.target = "charts#example/"+name
        if self.panel is None:
            from .window import AtlasWindow
            self.panel = AtlasWindow(entry,self,embedded=True)
            self.panel.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            self.layout().addWidget(self.panel)
        else:
            self.panel.select(entry)
        self._fit()
        self.gallery.hide()
        self.show()
        self._anchor(self)
        self.article.scroll_to(self)
        return True
