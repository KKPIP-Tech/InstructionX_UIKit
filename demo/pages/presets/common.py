# -*- coding: utf-8 -*-
"""预设示例共用的内容表面、图标和行间距。"""

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QWidget

from InstructionX_UIKit.theme import T, ThemeManager

from ...manual.primitives import column, icon, ink


def row(gap="layout.inline.gap"):
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(T(gap))
    return layout


class Panel(QFrame):
    """可插入布局的内容卡片。"""

    def __init__(self, parent=None, *, pad="space.4", gap="layout.card.gap"):
        super().__init__(parent)
        self.setProperty("role", "card")
        self.body = column(self, gap)
        self.body.setContentsMargins(*(T(pad),) * 4)


class Symbol(QWidget):
    """用主题色区分文档或功能类型，旁边的标题承担文本说明。"""

    def __init__(self, parent, name, tone="primary"):
        super().__init__(parent)
        self.name = name
        self.tone = tone
        side = T("space.10")
        self.setFixedSize(side, side)
        ThemeManager.instance().theme_changed.connect(self.update)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(ink(self.tone + ".subtle"))
        radius = T("radius.lg")
        painter.drawRoundedRect(self.rect(), radius, radius)
        size = T("space.5")
        target = QRect(0, 0, size, size)
        target.moveCenter(self.rect().center())
        icon(self.name, size, self.tone).paint(painter, target)
        painter.end()
