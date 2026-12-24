# -*- coding: utf-8 -*-
"""Markdown 源码与预览复合编辑器。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from ..i18n import bind_text
from ..components.markdown_view import MarkdownView
from .editor import CodeEditor

__all__ = ["MarkdownEditor"]


class MarkdownEditor(QWidget):
    """提供 Markdown 源码编辑、预览和分栏查看的纯组件。

    Markdown 文本始终由调用方提供，组件不读取文件、不保存文件，也不处理
    业务文档。预览复用 ``MarkdownView``，源码区复用 ``CodeEditor`` 的
    ``markdown`` 语言高亮和通用编辑能力。
    """

    MODES = ("source", "preview", "split")

    markdown_changed = Signal(str)
    text_edited = Signal()
    mode_changed = Signal(str)

    def __init__(
        self,
        markdown: str = "",
        mode: str = "split",
        parent=None,
    ) -> None:
        super().__init__(parent)
        if not isinstance(markdown, str):
            raise TypeError("markdown 必须是 str")
        if mode not in self.MODES:
            raise ValueError(f"未知 MarkdownEditor 模式: {mode!r}")

        self._markdown = markdown
        self._mode = mode
        self._syncing = False

        self._source = CodeEditor(self)
        bind_text(self._source, "editor.markdown_source", "accessibleName")
        self._source.set_language("markdown")
        self._source.text_edited.connect(self._on_source_edited)

        self._preview: MarkdownView | None = None
        self._split_sizes: list[int] | None = None
        self._layout_pending = True

        self._splitter = QSplitter(Qt.Horizontal, self)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.addWidget(self._source)
        self._splitter.setStretchFactor(0, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._splitter)

        bind_text(self, "editor.markdown", "accessibleName")
        self._set_markdown_widgets(markdown)
        self._apply_mode()

    def source_editor(self) -> CodeEditor:
        """返回 Markdown 源码编辑器。"""
        return self._source

    def preview(self) -> MarkdownView:
        """按需创建预览，并在返回前同步最新源码，保持当前模式。"""
        if self._preview is None:
            self._preview = MarkdownView(variant="plain", parent=self)
            bind_text(self._preview, "editor.markdown_preview", "accessibleName")
            self._preview.hide()
            self._splitter.addWidget(self._preview)
            self._splitter.setStretchFactor(1, 1)
            self._preview.setVisible(self._mode != "source")
        if self._preview.markdown() != self._markdown:
            self._preview.set_markdown(self._markdown)
        return self._preview

    def mode(self) -> str:
        """返回当前显示模式。"""
        return self._mode

    def set_mode(self, mode: str) -> None:
        """切换 ``source``、``preview`` 或 ``split`` 模式。"""
        if mode not in self.MODES:
            raise ValueError(f"未知 MarkdownEditor 模式: {mode!r}")
        if mode == self._mode:
            return
        if self._mode == "split" and not self._layout_pending:
            sizes = self._splitter.sizes()
            if len(sizes) == 2 and min(sizes) > 0:
                self._split_sizes = sizes
        self._mode = mode
        self._apply_mode()
        self.mode_changed.emit(mode)

    def markdown(self) -> str:
        """返回当前 Markdown 源文本。"""
        return self._markdown

    def text(self) -> str:
        """返回当前 Markdown 源文本的别名。"""
        return self._markdown

    def set_markdown(self, markdown: str) -> None:
        """用调用方提供的 Markdown 文本替换源码和预览。"""
        if not isinstance(markdown, str):
            raise TypeError("markdown 必须是 str")
        self._markdown = markdown
        self._set_markdown_widgets(markdown)

    def set_text(self, text: str) -> None:
        """设置 Markdown 文本的别名。"""
        self.set_markdown(text)

    def set_readonly(self, on: bool) -> None:
        """设置源码区只读状态，预览区始终只读。"""
        self._source.set_readonly(bool(on))

    def is_readonly(self) -> bool:
        """返回源码区是否只读。"""
        return self._source.text_area().isReadOnly()

    def _set_markdown_widgets(self, markdown: str) -> None:
        self._syncing = True
        try:
            self._source.set_text(markdown)
            self._sync_visible_preview()
        finally:
            self._syncing = False

    def _on_source_edited(self) -> None:
        if self._syncing:
            return
        markdown = self._source.text()
        if markdown == self._markdown:
            return
        self._markdown = markdown
        self._sync_visible_preview()
        self.markdown_changed.emit(markdown)
        self.text_edited.emit()

    def _sync_visible_preview(self) -> None:
        if self._mode != "source" and self.isVisible():
            self.preview()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._layout_pending:
            self._apply_mode()
        else:
            self._sync_visible_preview()

    def _apply_mode(self) -> None:
        source_visible = self._mode in ("source", "split")
        preview_visible = self._mode in ("preview", "split")
        self._source.setVisible(source_visible)
        self._sync_visible_preview()
        self._layout_pending = True
        if self._preview is None:
            return
        self._preview.setVisible(preview_visible)
        if not self.isVisible():
            return
        if self._mode == "split":
            # QSplitter 将 1 像素钳制到各自的最小宽度，传入真实宽度才能等分。
            half = max(1, self._splitter.width() // 2)
            self._splitter.setSizes(self._split_sizes or [half, half])
        self._layout_pending = False
