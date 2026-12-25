# -*- coding: utf-8 -*-
"""有界增量日志查看器组件。"""

from __future__ import annotations

from collections.abc import Iterable

from ..i18n import bind_text
from PySide6.QtCore import Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QPlainTextEdit

__all__ = ["LogViewer"]


class LogViewer(QPlainTextEdit):
    """只读的有界日志文本视图。

    日志行由调用方提供。组件只负责追加、清空、滚动和限制保留行数，
    不读取文件、不创建数据源，也不解析日志业务字段。
    """

    line_appended = Signal(str)
    lines_trimmed = Signal(int)

    def __init__(self, max_lines: int = 5000, parent=None) -> None:
        super().__init__(parent)
        self._max_lines = self._validate_max_lines(max_lines)
        self._filter_text = ""
        self._auto_scroll = True
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        bind_text(self, "log_viewer.name", "accessibleName")

    @property
    def max_lines(self) -> int:
        """返回最多保留的日志行数。"""
        return self._max_lines

    @property
    def filter_text(self) -> str:
        """返回当前的大小写不敏感文本过滤条件。"""
        return self._filter_text

    def set_filter_text(self, text: str) -> None:
        """设置展示过滤条件，空字符串表示显示全部日志。"""
        self._filter_text = str(text)
        self._apply_filter()

    @property
    def auto_scroll(self) -> bool:
        """返回追加日志时是否跟随滚动到末尾。"""
        return self._auto_scroll

    def set_auto_scroll(self, enabled: bool) -> None:
        """设置追加日志时是否自动滚动到末尾。"""
        self._auto_scroll = bool(enabled)

    def set_max_lines(self, max_lines: int) -> None:
        """设置最多保留的日志行数并立即裁剪已有内容。"""
        max_lines = self._validate_max_lines(max_lines)
        self._max_lines = max_lines
        self._trim_excess()

    def line_count(self) -> int:
        """返回当前日志行数。"""
        return 0 if not self.toPlainText() else self.document().blockCount()

    def append_line(self, line: str) -> None:
        """追加一行调用方提供的文本。"""
        self.append_lines((line,))

    def append_lines(self, lines: Iterable[str]) -> None:
        """批量追加文本行，并按最大行数裁剪最旧内容。"""
        if isinstance(lines, (str, bytes, bytearray)):
            raise TypeError("lines 必须是文本行数组")
        materialized = [str(line) for line in lines]
        if not materialized:
            return
        scroll_bar = self.verticalScrollBar()
        follow_tail = self._auto_scroll and scroll_bar.value() >= scroll_bar.maximum()
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.End)
        if self.toPlainText():
            cursor.insertText("\n")
        cursor.insertText("\n".join(materialized))
        self._trim_excess()
        if follow_tail:
            scroll_bar.setValue(scroll_bar.maximum())
        self._apply_filter()
        for line in materialized:
            self.line_appended.emit(line)

    def set_lines(self, lines: Iterable[str]) -> None:
        """替换全部日志内容并按最大行数保留最新行。"""
        if isinstance(lines, (str, bytes, bytearray)):
            raise TypeError("lines 必须是文本行数组")
        materialized = [str(line) for line in lines]
        if len(materialized) > self._max_lines:
            materialized = materialized[-self._max_lines :]
        self.setPlainText("\n".join(materialized))
        self._apply_filter()

    def clear_log(self) -> None:
        """清空日志内容。"""
        self.clear()

    @staticmethod
    def _validate_max_lines(max_lines: int) -> int:
        if isinstance(max_lines, bool) or not isinstance(max_lines, int):
            raise TypeError("max_lines 必须是正整数")
        if max_lines <= 0:
            raise ValueError("max_lines 必须是正整数")
        return max_lines

    def _trim_excess(self) -> None:
        count = self.line_count()
        excess = count - self._max_lines
        if excess <= 0:
            return
        document = self.document()
        first_kept = document.findBlockByNumber(excess)
        cursor = QTextCursor(document)
        cursor.setPosition(0)
        cursor.setPosition(first_kept.position(), QTextCursor.KeepAnchor)
        cursor.removeSelectedText()
        self.lines_trimmed.emit(excess)

    def _apply_filter(self) -> None:
        """按调用方条件隐藏不匹配的文本块。"""
        condition = self._filter_text.casefold()
        document = self.document()
        block = document.begin()
        while block.isValid():
            block.setVisible(not condition or condition in block.text().casefold())
            block = block.next()
        document.markContentsDirty(0, document.characterCount())
