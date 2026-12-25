# -*- coding: utf-8 -*-
"""可复用的标签工作区视图。

``WorkspaceView`` 组合 ``TabWorkspace`` 和可选的 ``BottomPanel``。两类
内容均由调用方提供，视图只负责容器关系、可见状态和分隔条尺寸。
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from .bottom_panel import BottomPanel
from .tab_workspace import TabWorkspace

__all__ = ["WorkspaceView"]


class WorkspaceView(QWidget):
    """中心标签区与可选底部面板的工作区容器。"""

    current_tab_changed = Signal(str)
    tab_close_requested = Signal(str)
    bottom_panel_visibility_changed = Signal(bool)

    def __init__(
        self,
        *,
        tabs: TabWorkspace | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._tabs = tabs or TabWorkspace(self)
        if not isinstance(self._tabs, TabWorkspace):
            raise TypeError("tabs 必须是 TabWorkspace")
        if self._tabs.parent() is not self:
            self._tabs.setParent(self)

        self._splitter = QSplitter(Qt.Vertical, self)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.addWidget(self._tabs)
        self._bottom: BottomPanel | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._splitter)

        self._tabs.currentChanged.connect(self._on_current_changed)
        self._tabs.tab_close_requested.connect(self.tab_close_requested)

    @property
    def tab_workspace(self) -> TabWorkspace:
        """返回中心标签工作区。"""
        return self._tabs

    @property
    def bottom_panel(self) -> BottomPanel | None:
        """返回当前底部面板。"""
        return self._bottom

    @property
    def splitter(self) -> QSplitter:
        """返回中心区与底部区之间的分隔器。"""
        return self._splitter

    def set_bottom_panel(
        self,
        widget: QWidget,
        title: str = "",
        *,
        closable: bool = True,
        visible: bool = True,
    ) -> QWidget | None:
        """设置底部内容并返回被替换的旧 QWidget。"""
        if not isinstance(widget, QWidget):
            raise TypeError("底部面板内容必须是 QWidget")
        old = self.clear_bottom_panel()
        panel = BottomPanel(title, widget, closable=closable, parent=self._splitter)
        panel.visibility_changed.connect(self._on_bottom_visibility_changed)
        self._bottom = panel
        self._splitter.addWidget(panel)
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)
        panel.set_panel_visible(visible)
        if visible:
            self._ensure_bottom_size()
        return old

    def clear_bottom_panel(self) -> QWidget | None:
        """移除底部面板并返回其内容 QWidget。"""
        panel = self._bottom
        if panel is None:
            return None
        self._bottom = None
        panel.visibility_changed.disconnect(self._on_bottom_visibility_changed)
        content = panel.take_content()
        panel.setParent(None)
        panel.deleteLater()
        self.bottom_panel_visibility_changed.emit(False)
        return content

    def set_bottom_panel_visible(self, visible: bool) -> bool:
        """设置底部面板可见性，未配置面板时返回 ``False``。"""
        if self._bottom is None:
            return False
        result = self._bottom.set_panel_visible(visible)
        if result:
            self._ensure_bottom_size()
        return result

    def is_bottom_panel_visible(self) -> bool:
        """返回底部面板是否存在且可见。"""
        return self._bottom is not None and self._bottom.is_panel_visible()

    def splitter_sizes(self) -> tuple[int, ...]:
        """返回当前分隔器尺寸，可由调用方持久化。"""
        return tuple(int(size) for size in self._splitter.sizes())

    def restore_splitter_sizes(self, sizes: Sequence[int]) -> bool:
        """恢复分隔器尺寸，尺寸数量必须与当前区块一致。"""
        if isinstance(sizes, (str, bytes, bytearray)):
            return False
        try:
            values = tuple(int(size) for size in sizes)
        except (TypeError, ValueError):
            return False
        if len(values) != self._splitter.count() or any(size < 0 for size in values):
            return False
        self._splitter.setSizes(list(values))
        return True

    def _ensure_bottom_size(self) -> None:
        if self._bottom is None or not self._bottom.is_panel_visible():
            return
        sizes = self._splitter.sizes()
        if len(sizes) != 2 or sizes[1] > 0:
            return
        height = max(1, self.height())
        bottom_height = min(240, max(80, height // 3))
        self._splitter.setSizes([max(1, height - bottom_height), bottom_height])

    def _on_current_changed(self, index: int) -> None:
        self.current_tab_changed.emit(self._tabs.tab_id(index) or "")

    def _on_bottom_visibility_changed(self, visible: bool) -> None:
        self.bottom_panel_visibility_changed.emit(bool(visible))

