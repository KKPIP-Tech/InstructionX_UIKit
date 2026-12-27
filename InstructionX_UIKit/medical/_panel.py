# -*- coding: utf-8 -*-
"""原生面板共用的排版、语言和生命周期。"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import tr, watch
from ..theme import T, ThemeManager, set_font, set_property


def layout(parent, horizontal=False, *, margin=0, gap="layout.inline.gap"):
    box = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    box.setContentsMargins(margin, margin, margin, margin)
    box.setSpacing(T(gap))
    return box


def caption(parent, text="", scale="md", weight="regular", role="primary", *, wrap=False):
    child = QLabel(str(text), parent)
    child.setTextFormat(Qt.PlainText)
    child.setWordWrap(wrap)
    set_font(child, scale, weight)
    set_property(child, "role", role)
    return child


def card(parent):
    frame = QFrame(parent)
    set_property(frame, "role", "card")
    return frame


class Panel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._texts = {}
        self._read_only = False
        self._body = layout(self, margin=T("layout.gutter"), gap="layout.card.gap")
        self._top = QWidget(self)
        self._bar = layout(self._top, True)
        self._title = caption(self._top, scale="title.md", weight="bold")
        self._bar.addWidget(self._title)
        self._body.addWidget(self._top)
        ThemeManager.instance().theme_changed.connect(self._theme)
        watch(self, "_translate")

    def _theme(self):
        self.update()

    def sizeHint(self):
        return QSize(920, 518)

    def set_texts(self, texts):
        """按键覆盖当前组件文案。空映射恢复语言目录。"""
        self._texts = dict(texts or {})
        self._translate()

    def set_read_only(self, enabled):
        """限制编辑，仍可查看内容与切换选区。"""
        self._read_only = bool(enabled)
        self._translate()

    def _text(self, key, **fields):
        if key in self._texts:
            return self._texts[key].format(**fields)
        return tr(self, "medical."+key, **fields)

    def _translate(self):
        self.update()
