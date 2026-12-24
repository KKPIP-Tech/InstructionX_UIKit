# -*- coding: utf-8 -*-
"""基于 CodeEditor 的 JSON 编辑器组件。"""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..i18n import bind_text
from .editor import CodeEditor

__all__ = ["JsonEditor"]


class JsonEditor(QWidget):
    """提供 JSON 文本编辑、格式化和校验的复合组件。

    JSON 值由调用方通过 ``set_json`` 提供。组件只负责文本编辑和语法校验，
    不读取文件、不访问网络，也不处理业务对象。
    """

    validation_changed = Signal(bool, str)
    json_changed = Signal(object)

    def __init__(self, value: Any = None, indent: int = 2, parent=None) -> None:
        super().__init__(parent)
        self._indent = self._validate_indent(indent)
        self._last_error = ""
        self._editor = CodeEditor(self)
        self._editor.set_language("json")
        self._editor.text_edited.connect(self._on_text_edited)
        bind_text(self._editor, "editor.json", "accessibleName")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self._editor)
        if value is None:
            self._editor.set_text("null")
        else:
            self.set_json(value)

    def editor(self) -> CodeEditor:
        """返回内部 ``CodeEditor``，供宿主配置通用编辑能力。"""
        return self._editor

    @property
    def indent(self) -> int:
        """返回格式化缩进空格数。"""
        return self._indent

    def set_indent(self, indent: int) -> None:
        """设置格式化缩进，不自动改写当前文本。"""
        self._indent = self._validate_indent(indent)

    def set_json(self, value: Any) -> None:
        """用 JSON 可序列化值替换文本并格式化。"""
        try:
            text = json.dumps(
                value,
                ensure_ascii=False,
                indent=self._indent,
                separators=(",", ": "),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"值无法序列化为 JSON: {exc}") from exc
        self._editor.set_text(text)
        self.validate()

    def set_text(self, text: str) -> None:
        """直接替换 JSON 文本，非法内容保留供宿主继续编辑。"""
        self._editor.set_text(str(text))

    def text(self) -> str:
        """返回当前 JSON 文本。"""
        return self._editor.text()

    def json_value(self) -> Any:
        """解析当前文本并返回 JSON 值，非法文本抛出 ``ValueError``。"""
        try:
            value = json.loads(self.text())
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            message = str(exc)
            self._set_validation(False, message)
            raise ValueError(f"JSON 无效: {message}") from exc
        self._set_validation(True, "")
        return value

    def validate(self) -> bool:
        """校验当前文本并返回是否为合法 JSON。"""
        try:
            value = json.loads(self.text())
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            self._set_validation(False, str(exc))
            return False
        self._set_validation(True, "")
        self.json_changed.emit(value)
        return True

    def last_error(self) -> str:
        """返回最近一次校验失败消息，成功时为空字符串。"""
        return self._last_error

    def set_readonly(self, on: bool) -> None:
        """设置内部编辑器只读状态。"""
        self._editor.set_readonly(on)

    def _on_text_edited(self) -> None:
        self.validate()

    def _set_validation(self, valid: bool, message: str) -> None:
        self._last_error = "" if valid else str(message)
        self.validation_changed.emit(bool(valid), self._last_error)

    @staticmethod
    def _validate_indent(indent: int) -> int:
        if isinstance(indent, bool) or not isinstance(indent, int):
            raise TypeError("indent 必须是正整数")
        if indent <= 0:
            raise ValueError("indent 必须是正整数")
        return indent
