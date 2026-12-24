# -*- coding: utf-8 -*-
"""工作区底部面板容器。

``BottomPanel`` 只管理调用方提供的 QWidget、标题和可见状态。它不创建
业务数据，也不依赖宿主窗口、任务服务或插件管理器。
"""

from __future__ import annotations

from ..i18n import bind_default, bind_text, default_text
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from InstructionX_UIKit.theme import T, set_font, set_property

__all__ = ["BottomPanel"]


class BottomPanel(QFrame):
    """带标题栏和隐藏请求的底部面板。"""

    visibility_changed = Signal(bool)
    closed = Signal()

    def __init__(
        self,
        title: str = "",
        content: QWidget | None = None,
        *,
        closable: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._closable = bool(closable)
        self._panel_visible = True

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._header = QWidget(self)
        set_property(self._header, "role", "topbar")
        header = QHBoxLayout(self._header)
        header.setContentsMargins(
            T("space.3"), T("space.2"), T("space.3"), T("space.2")
        )
        header.setSpacing(T("layout.icon.gap"))
        self._title_label = QLabel(self._header)
        set_font(self._title_label, "sm", "semibold")
        header.addWidget(self._title_label, 1)
        self._hide_button = QToolButton(self._header)
        bind_text(self._hide_button, "bottom_panel.hide")
        bind_text(self._hide_button, "bottom_panel.hide_name", "accessibleName")
        self._hide_button.clicked.connect(self.hide_panel)
        header.addWidget(self._hide_button, 0)
        root.addWidget(self._header)

        self._content_host = QWidget(self)
        set_property(self._content_host, "role", "plain")
        self._content_layout = QVBoxLayout(self._content_host)
        self._content_layout.setContentsMargins(
            T("space.3"), T("space.2"), T("space.3"), T("space.3")
        )
        self._content_layout.setSpacing(T("space.2"))
        root.addWidget(self._content_host, 1)

        self.set_title(title)
        self.set_closable(self._closable)
        if content is not None:
            self.set_content(content)

    def title(self) -> str:
        """返回面板标题。"""
        return self._title_label.text()

    def set_title(self, title: str) -> None:
        """设置面板标题，空标题且不可关闭时隐藏标题栏。"""
        self._title_label.setText(str(title))
        bind_default(self, str(title) or default_text("bottom_panel.name"), "accessibleName")
        self._update_header_visibility()

    def is_closable(self) -> bool:
        """返回是否显示隐藏按钮。"""
        return self._closable

    def set_closable(self, closable: bool) -> None:
        """设置是否显示隐藏按钮。"""
        self._closable = bool(closable)
        self._hide_button.setVisible(self._closable)
        self._update_header_visibility()

    def content(self) -> QWidget | None:
        """返回当前内容 QWidget。"""
        item = self._content_layout.itemAt(0)
        return item.widget() if item is not None else None

    def set_content(self, widget: QWidget) -> QWidget | None:
        """替换内容并返回旧 QWidget，旧内容会解除父级关系。"""
        if not isinstance(widget, QWidget):
            raise TypeError("BottomPanel 内容必须是 QWidget")
        old = self.take_content()
        self._content_layout.addWidget(widget)
        return old

    def take_content(self) -> QWidget | None:
        """移除并返回当前内容 QWidget。"""
        item = self._content_layout.takeAt(0)
        if item is None:
            return None
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
        return widget

    def set_panel_visible(self, visible: bool) -> bool:
        """设置面板可见状态并返回规范化后的状态。"""
        visible = bool(visible)
        if self._panel_visible == visible:
            return visible
        self._panel_visible = visible
        self.setVisible(visible)
        self.visibility_changed.emit(visible)
        return visible

    def is_panel_visible(self) -> bool:
        """返回通过面板 API 设置的可见状态。"""
        return self._panel_visible

    def hide_panel(self) -> None:
        """发出关闭请求并隐藏面板。"""
        self.set_panel_visible(False)
        self.closed.emit()

    def _update_header_visibility(self) -> None:
        self._header.setVisible(bool(self.title()) or self._closable)
