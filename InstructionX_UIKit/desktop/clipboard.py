# -*- coding: utf-8 -*-
"""跨组件剪贴板访问契约。"""

from __future__ import annotations

from PySide6.QtCore import QMimeData, QObject, Signal
from PySide6.QtGui import QClipboard, QGuiApplication

__all__ = ["ClipboardManager"]


class ClipboardManager(QObject):
    """统一读写 Qt 系统剪贴板，不解析宿主业务数据。"""

    changed = Signal(object)

    def __init__(
        self,
        clipboard: QClipboard | None = None,
        parent: QObject | None = None,
    ) -> None:
        clipboard = clipboard or self._application_clipboard()
        if not isinstance(clipboard, QClipboard):
            raise TypeError("clipboard 必须是 QClipboard")
        super().__init__(parent)
        self._clipboard = clipboard
        clipboard.dataChanged.connect(self._on_data_changed)

    @staticmethod
    def _application_clipboard() -> QClipboard:
        application = QGuiApplication.instance()
        if application is None:
            raise RuntimeError("ClipboardManager 需要先创建 QGuiApplication")
        clipboard = application.clipboard()
        if not isinstance(clipboard, QClipboard):
            raise RuntimeError("当前 Qt 应用没有可用剪贴板")
        return clipboard

    @property
    def clipboard(self) -> QClipboard:
        """返回被包装的 Qt 剪贴板对象。"""
        return self._clipboard

    @property
    def formats(self) -> tuple[str, ...]:
        """返回当前剪贴板 MIME 类型。"""
        mime_data = self._clipboard.mimeData()
        return tuple(mime_data.formats()) if mime_data is not None else ()

    @property
    def text(self) -> str:
        """返回当前剪贴板文本。"""
        return self._clipboard.text()

    def set_text(self, text: str) -> None:
        """写入文本并替换当前剪贴板内容。"""
        self._clipboard.setText(str(text))

    def set_data(
        self,
        mime_type: str,
        data: bytes | bytearray | memoryview,
        *,
        text: str | None = None,
    ) -> None:
        """写入宿主提供的 MIME 原始字节，可选同步设置文本表示。"""
        mime_type = str(mime_type).strip()
        if not mime_type:
            raise ValueError("mime_type 不能为空")
        try:
            raw = bytes(data)
        except (TypeError, ValueError) as exc:
            raise TypeError("data 必须是 bytes-like") from exc
        mime_data = QMimeData()
        mime_data.setData(mime_type, raw)
        if text is not None:
            mime_data.setText(str(text))
        self._clipboard.setMimeData(mime_data)

    def has_format(self, mime_type: str) -> bool:
        """返回当前剪贴板是否包含指定 MIME 类型。"""
        mime_data = self._clipboard.mimeData()
        return mime_data is not None and mime_data.hasFormat(
            str(mime_type).strip()
        )

    def data(self, mime_type: str) -> bytes | None:
        """读取指定 MIME 原始字节，不存在时返回 ``None``。"""
        mime_type = str(mime_type).strip()
        mime_data = self._clipboard.mimeData()
        if mime_data is None or not mime_data.hasFormat(mime_type):
            return None
        return bytes(mime_data.data(mime_type))

    def clear(self) -> None:
        """清空系统剪贴板。"""
        self._clipboard.clear()

    def close(self) -> None:
        """解除 Qt 剪贴板信号连接。"""
        try:
            self._clipboard.dataChanged.disconnect(self._on_data_changed)
        except (RuntimeError, TypeError):
            pass

    def _on_data_changed(self) -> None:
        self.changed.emit(self.formats)
