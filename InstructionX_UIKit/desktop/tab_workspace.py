# -*- coding: utf-8 -*-
"""基于 QTabWidget 的稳定 ID 标签工作区。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QTabWidget, QWidget

from ..i18n import bind_text
from .._tab_bar import _TabBar, _set_tab_text, _set_tabs_closable

__all__ = ["TabWorkspace"]


class TabWorkspace(QTabWidget):
    """管理稳定 tab ID 和内容 QWidget 的标签工作区。

    标签的标题、内容和业务状态都由调用方提供。移除标签时组件会解除内容
    QWidget 的父级关系并返回它，调用方可以决定复用或销毁内容。
    """

    tab_close_requested = Signal(str)
    tab_removed = Signal(str)

    def __init__(
        self,
        closable: bool = True,
        movable: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setTabBar(_TabBar(self))
        bind_text(self, "tabs.workspace", "accessibleName")
        self._closable = bool(closable)
        self._movable = bool(movable)
        self.setTabsClosable(self._closable)
        self.setMovable(self._movable)
        self.setDocumentMode(True)
        self.setUsesScrollButtons(True)
        self.tabCloseRequested.connect(self._on_tab_close_requested)

    def setTabText(self, index, text):
        _set_tab_text(self, index, text)

    def setTabsClosable(self, closable):
        """恢复全局关闭入口时保留每个固定标签的限制。"""
        _set_tabs_closable(self, closable)
        self._closable = bool(closable)
        if self._closable and isinstance(self.tabBar(), _TabBar):
            for index in range(self.count()):
                if self.widget(index).property("uikclosable") is False:
                    self.tabBar().remove_close_button(index)

    def add_tab(
        self,
        tab_id: str,
        widget: QWidget,
        title: str,
        *,
        closable: bool | None = None,
    ) -> int:
        """追加标签并返回当前下标。"""
        tab_id = str(tab_id).strip()
        if not tab_id:
            raise ValueError("tab_id 不能为空")
        if self.index_of(tab_id) >= 0:
            raise ValueError(f"tab_id 已存在: {tab_id!r}")
        if not isinstance(widget, QWidget):
            raise TypeError("tab 内容必须是 QWidget")

        widget.setProperty("uiktabid", tab_id)
        index = self.addTab(widget, str(title))
        widget_closable = self._closable if closable is None else bool(closable)
        widget.setProperty("uikclosable", widget_closable)
        if self._closable and not widget_closable and isinstance(self.tabBar(), _TabBar):
            self.tabBar().remove_close_button(index)
        return index

    def tab_id(self, index: int) -> str | None:
        """返回下标对应的稳定 ID。"""
        widget = self.widget(int(index))
        if widget is None:
            return None
        value = widget.property("uiktabid")
        return str(value) if value else None

    def index_of(self, tab_id: str) -> int:
        """按稳定 ID 查找标签下标，不存在时返回 ``-1``。"""
        tab_id = str(tab_id)
        for index in range(self.count()):
            if self.tab_id(index) == tab_id:
                return index
        return -1

    @property
    def tab_ids(self) -> tuple[str, ...]:
        """按当前视觉顺序返回全部稳定 ID。"""
        return tuple(
            tab_id for index in range(self.count())
            if (tab_id := self.tab_id(index)) is not None
        )

    @property
    def current_tab_id(self) -> str | None:
        """返回当前标签稳定 ID。"""
        return self.tab_id(self.currentIndex())

    def set_current_tab(self, tab_id: str) -> bool:
        """切换到指定标签，找不到时返回 ``False``。"""
        index = self.index_of(tab_id)
        if index < 0:
            return False
        self.setCurrentIndex(index)
        return True

    def set_tab_title(self, tab_id: str, title: str) -> bool:
        """更新标签标题，找不到时返回 ``False``。"""
        index = self.index_of(tab_id)
        if index < 0:
            return False
        self.setTabText(index, str(title))
        return True

    def remove_tab(self, tab_id: str) -> QWidget | None:
        """移除标签并返回脱离父级的内容 QWidget。"""
        index = self.index_of(tab_id)
        if index < 0:
            return None
        widget = self.widget(index)
        self.removeTab(index)
        if widget is not None:
            widget.setParent(None)
        self.tab_removed.emit(str(tab_id))
        return widget

    def close_tab(self, tab_id: str) -> bool:
        """按 ID 移除标签，成功时返回 ``True``。"""
        return self.remove_tab(tab_id) is not None

    def _on_tab_close_requested(self, index: int) -> None:
        tab_id = self.tab_id(index)
        if tab_id is None:
            return
        widget = self.widget(index)
        if widget is not None and not bool(widget.property("uikclosable")):
            return
        self.tab_close_requested.emit(tab_id)
