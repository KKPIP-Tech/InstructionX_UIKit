# -*- coding: utf-8 -*-
"""用可选的线框缩略图组织布局目录，直接打开相应完整教程。"""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

from InstructionX_UIKit.components import Button
from InstructionX_UIKit.layouts import CardGrid
from InstructionX_UIKit.theme import T, ThemeManager

from ...manual.primitives import ink, label
from .common import Panel, row
from .landscape import blend

# 在十二列、八行的示意画布上画出真实布局的主要区域。
_SKETCHES = (
    ("dashboard_grid", "数据看板", "指标、趋势和明细", "primary",
     [(x, 0, 3, 2) for x in (0, 3, 6, 9)] + [(0, 2, 8, 4), (8, 2, 4, 4), (0, 6, 12, 2)]),
    ("holy_grail", "写作工作台", "双侧栏与可拖动主区", "success",
     [(0, 0, 12, 1), (0, 1, 3, 6), (3, 1, 6, 6), (9, 1, 3, 6), (0, 7, 12, 1)]),
    ("master_detail", "审阅收件箱", "记录列表与正文", "warning",
     [(0, y, 4, 2) for y in (0, 2, 4, 6)] + [(4, 0, 8, 8)]),
    ("hero_section", "产品首页", "主标题、插图和操作", "danger",
     [(0, 1, 5, 2), (0, 3, 5, 1), (0, 5, 2, 1.5), (2, 5, 3, 1.5), (5, 0, 7, 8)]),
    ("waterfall", "作品集", "按最短列排布图片", "success",
     [(0, 0, 4, 5), (0, 5, 4, 3), (4, 0, 4, 3), (4, 3, 4, 5), (8, 0, 4, 4), (8, 4, 4, 4)]),
    ("single_column", "阅读页", "单列正文与媒体", "primary",
     [(2, 0, 5, 1), (2, 1, 8, 4), (2, 5, 8, 1), (2, 6, 8, 1), (2, 7, 5, 1)]),
    ("split_panel", "分栏阅读器", "目录与条目联动", "danger",
     [(0, 0, 2, 8), (2, 0, 4, 8), (6, 0, 6, 8)]),
    ("centered_container", "偏好设置", "等宽的并列选项", "warning",
     [(1, 0, 6, 1.5), (9, 0, 2, 1.5)] + [(x, y, 10 / 3, 3) for x in (1, 13 / 3, 23 / 3)
                                          for y in (1.75, 4.75)]),
)


class Sketch(QAbstractButton):
    def __init__(self, name, style, blocks, parent):
        super().__init__(parent)
        self.style_key, self.blocks = style, blocks
        self.setFixedHeight(T("space.16") * 2)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"打开{name}教程")
        ThemeManager.instance().theme_changed.connect(self.update)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        radius = T("radius.md")
        shade = ink(self.style_key)
        surface = ink("bg.base")
        focus = self.hasFocus() and self.window().isActiveWindow()
        p.setPen(QPen(ink("focus"), 2) if focus else Qt.NoPen)
        p.setBrush(ink(self.style_key + ".subtle"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), radius, radius)
        h = min(self.height() - T("space.8"), self.width() * .54)
        w = h * 1.46
        p.translate((self.width() - w) / 2, (self.height() - h) / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(surface)
        p.drawRoundedRect(QRectF(-5, -5, w + 10, h + 10), radius, radius)
        primary = .98 if self.isDown() or self.underMouse() else .82
        for i, (x, y, width, height) in enumerate(self.blocks):
            p.setBrush(blend(surface, shade, primary if i == 0 else .26 + (i % 3) * .1))
            area = QRectF(x * w / 12, y * h / 8, width * w / 12, height * h / 8)
            p.drawRoundedRect(area.adjusted(2, 2, -2, -2), 3, 3)
        p.end()


class Template(Panel):
    requested = Signal(str)

    def __init__(self, key, name, caption, style, blocks):
        super().__init__(pad="layout.card.pad_x")
        self.key = key
        self.cover = Sketch(name, style, blocks, self)
        self.cover.clicked.connect(self._open)
        self.body.addWidget(self.cover)
        self.body.addWidget(label(self, name, "title.md", "semibold"))
        self.body.addWidget(label(self, caption, "md", role="secondary", wrap=True))
        self.body.addStretch(1)
        tools = row("space.1")
        self.pin = Button("收藏", variant="text", parent=self)
        self.pin.setAccessibleName("收藏" + name)
        self.pin.setCheckable(True)
        self.pin.toggled.connect(self._save)
        tools.addWidget(self.pin)
        tools.addStretch(1)
        self.open = Button("打开", parent=self)
        self.open.setAccessibleName("打开" + name)
        self.open.clicked.connect(self._open)
        tools.addWidget(self.open)
        self.body.addLayout(tools)

    def _save(self, checked):
        self.pin.setText("已收藏" if checked else "收藏")
        self.pin.set_variant("link" if checked else "text")

    def _open(self):
        self.requested.emit(self.key)


class Templates(CardGrid):
    navigate_requested = Signal(str)

    def __init__(self):
        self.templates = [Template(*spec) for spec in _SKETCHES]
        super().__init__(items=self.templates)
        for item in self.templates:
            item.requested.connect(self.navigate_requested)
