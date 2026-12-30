# -*- coding: utf-8 -*-
"""图表手册主视图。左侧索引和右侧详情共享手册的前进、后退及搜索。"""

from PySide6.QtCore import QEvent, QPoint
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from InstructionX_UIKit.theme import T
from ...manual.primitives import Rule
from .directory import Directory
from .reader import Reader


class Gallery(QWidget):
    section_title = "图表目录"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.article = self.page = None
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(T("layout.gutter"))
        self.directory = Directory(self)
        row.addWidget(self.directory)
        row.addWidget(Rule(self, vertical=True))
        self.reader = Reader(self.directory, self)
        row.addWidget(self.reader, 1)
        self.directory.requested.connect(self.request)
        self.reader.requested.connect(self.request)
        self.setFixedHeight(T("breakpoint.sm"))
        # 在整页挂到已显示的手册窗口前创建首张真图。Qt 在挂载子树时
        # 识别 QRhiWidget，等到首个 showEvent 才创建会错过顶层的合成初始化。
        self.reader.locate("atlas/line")

    def attach(self, page):
        self.page = page
        page.viewport().installEventFilter(self)

    def request(self, route):
        if self.article is None:
            self.reader.locate(route)
        else:
            self.article.navigate_requested.emit("charts#"+route)

    def _fit(self):
        if self.page is None:
            return
        root = self.page.widget()
        header = root.layout().itemAt(0).widget()
        height = self.page.viewport().height()
        width = self.page.viewport().width()
        layout = root.layout()
        margins = layout.contentsMargins()
        available = width - margins.left() - margins.right()
        head = header.heightForWidth(available) if header.hasHeightForWidth() else header.sizeHint().height()
        top = head + layout.spacing() + margins.top()
        self.setFixedHeight(max(T("breakpoint.sm")-2*T("space.16"), height-top-T("layout.page.pad")))
        self.directory.setFixedWidth(T("layout.sidebar.w")-(
            T("space.12") if width < T("breakpoint.lg") else T("space.6") if width < T("breakpoint.xl") else 0))

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Resize, QEvent.Show):
            self._fit()
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def locate(self, location):
        if not location:
            return True
        if not self.reader.locate(location):
            return False
        if self.article is not None:
            # 切换时保留页头；从下方的教程或搜索跳回时恢复整个预览。
            y = self.mapTo(self.page.viewport(), QPoint()).y()
            if y < 0:
                self.article.scroll_to(self.article._head)
            elif y+self.height() > self.page.viewport().height():
                self.article.scroll_to(self)
        return True
