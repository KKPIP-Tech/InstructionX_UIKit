# -*- coding: utf-8 -*-
"""数据视图过滤面板。

``FilterPanel`` 只提供过滤文本输入、清空操作和
``DataFilterProxyModel`` 连接。过滤列、模型数据和业务查询语义均由调用方
控制。
"""

from __future__ import annotations

from collections.abc import Iterable

from ..i18n import bind_default, bind_text, default_text, text_value
from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QToolButton, QWidget
from shiboken6 import isValid

from InstructionX_UIKit.data import DataFilterProxyModel
from InstructionX_UIKit.theme import T, set_font, set_property

__all__ = ["FilterPanel"]


class FilterPanel(QWidget):
    """可选绑定数据过滤代理模型的文本过滤条。"""

    filter_changed = Signal(str)
    cleared = Signal()

    def __init__(
        self,
        proxy: DataFilterProxyModel | None = None,
        *,
        placeholder: str = default_text("filter_panel.placeholder"),
        parent=None,
    ) -> None:
        super().__init__(parent)
        set_property(self, "role", "plain")
        self._proxy: DataFilterProxyModel | None = None
        self._filter_columns: tuple[int, ...] | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(T("layout.icon.gap"))
        self._label = QLabel(self)
        bind_text(self._label, "filter_panel.label")
        set_font(self._label, "sm", "semibold")
        layout.addWidget(self._label, 0)
        self._search = QLineEdit(self)
        bind_default(self._search, text_value(placeholder), "placeholderText")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._on_search_changed)
        layout.addWidget(self._search, 1)
        self._clear_button = QToolButton(self)
        bind_text(self._clear_button, "filter_panel.clear")
        bind_text(self._clear_button, "filter_panel.clear_name", "accessibleName")
        self._clear_button.clicked.connect(self.clear_filter)
        layout.addWidget(self._clear_button, 0)
        self._update_clear_button()

        if proxy is not None:
            self.set_proxy(proxy)

    def search_input(self) -> QLineEdit:
        """返回过滤输入控件。"""
        return self._search

    def proxy(self) -> DataFilterProxyModel | None:
        """返回当前绑定的过滤代理模型。"""
        # 面板可能持有代理的最后一个引用。在 destroyed 回调中释放该引用会
        # 与 PySide 的包装对象析构重入，改为在每次访问前清理已失效的代理。
        if self._proxy is not None and not isValid(self._proxy):
            self._proxy = None
        return self._proxy

    def set_proxy(self, proxy: DataFilterProxyModel | None) -> None:
        """绑定或解除过滤代理模型。"""
        if proxy is not None and not isinstance(proxy, DataFilterProxyModel):
            raise TypeError("FilterPanel proxy 必须是 DataFilterProxyModel")
        if proxy is not None and not isValid(proxy):
            raise ValueError("过滤代理模型已销毁")
        previous = self.proxy()
        if proxy is previous:
            return
        if previous is not None:
            previous.filter_text_changed.disconnect(self._on_proxy_filter_changed)
        self._proxy = proxy
        if proxy is None:
            return
        proxy.filter_text_changed.connect(self._on_proxy_filter_changed)
        if self._filter_columns is not None:
            proxy.set_filter_columns(self._filter_columns)
        with QSignalBlocker(self._search):
            self._search.setText(proxy.filter_text())
        self._update_clear_button()

    def filter_text(self) -> str:
        """返回当前过滤文本。"""
        return self._search.text()

    def set_filter_text(self, text: str) -> None:
        """设置过滤文本并同步代理模型。"""
        self._search.setText(str(text))

    def clear_filter(self) -> None:
        """清空过滤文本并发出清空信号。"""
        proxy = self.proxy()
        if proxy is not None:
            proxy.clear_filter()
        else:
            self._search.clear()
        self.cleared.emit()

    def set_filter_columns(self, columns: Iterable[int] | None) -> None:
        """设置代理模型参与匹配的列下标。"""
        if columns is None:
            self._filter_columns = None
        else:
            values = []
            for column in columns:
                index = int(column)
                if index < 0:
                    raise ValueError("过滤列下标不能为负数")
                if index not in values:
                    values.append(index)
            self._filter_columns = tuple(values)
        proxy = self.proxy()
        if proxy is not None:
            proxy.set_filter_columns(self._filter_columns)

    def filter_columns(self) -> tuple[int, ...] | None:
        """返回过滤列快照。"""
        return self._filter_columns

    def set_placeholder_text(self, text: str) -> None:
        """设置输入框占位文案。"""
        bind_default(self._search, str(text), "placeholderText")

    def _on_search_changed(self, text: str) -> None:
        self._update_clear_button()
        proxy = self.proxy()
        if proxy is None:
            self.filter_changed.emit(text)
            return
        if proxy.filter_text() != text:
            proxy.set_filter_text(text)

    def _on_proxy_filter_changed(self, text: str) -> None:
        if self._search.text() != text:
            with QSignalBlocker(self._search):
                self._search.setText(text)
            self._update_clear_button()
        self.filter_changed.emit(text)

    def _update_clear_button(self) -> None:
        self._clear_button.setEnabled(bool(self._search.text()))
