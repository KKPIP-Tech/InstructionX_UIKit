# -*- coding: utf-8 -*-
"""跨组件 MIME 拖放协议。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, Signal
from PySide6.QtWidgets import QWidget

__all__ = ["DragDropPayload", "DragDropManager"]


@dataclass(frozen=True)
class DragDropPayload:
    """宿主提供的 MIME 字节载荷。

    UIKit 只保留 MIME 类型和原始字节，不解析文件、JSON 或业务对象。
    """

    mime_type: str
    data: bytes

    def __post_init__(self) -> None:
        mime_type = str(self.mime_type).strip()
        if not mime_type:
            raise ValueError("mime_type 不能为空")
        object.__setattr__(self, "mime_type", mime_type)
        if isinstance(self.data, str):
            raise TypeError("data 必须是 bytes-like")
        try:
            data = bytes(self.data)
        except (TypeError, ValueError) as exc:
            raise TypeError("data 必须是 bytes-like") from exc
        object.__setattr__(self, "data", data)


DropHandler = Callable[[DragDropPayload], bool | None]


class DragDropManager(QObject):
    """把一个 QWidget 绑定到宿主提供的 MIME 拖放处理器。"""

    drag_state_changed = Signal(bool)
    payload_dropped = Signal(object, bool)

    def __init__(self, target: QWidget, parent: QObject | None = None) -> None:
        if not isinstance(target, QWidget):
            raise TypeError("target 必须是 QWidget")
        super().__init__(parent or target)
        self._target: QWidget | None = target
        self._handlers: dict[str, DropHandler | None] = {}
        self._was_accept_drops = bool(target.acceptDrops())
        self._drag_active = False
        target.setAcceptDrops(True)
        target.installEventFilter(self)

    @property
    def target(self) -> QWidget | None:
        """返回当前拖放目标。"""
        return self._target

    @property
    def mime_types(self) -> tuple[str, ...]:
        """返回按注册顺序排列的 MIME 类型。"""
        return tuple(self._handlers)

    @property
    def drag_active(self) -> bool:
        """返回当前是否处于可接受拖放状态。"""
        return self._drag_active

    def register(
        self,
        mime_type: str,
        handler: DropHandler | None = None,
        *,
        replace: bool = False,
    ) -> None:
        """注册 MIME 类型和可选宿主处理器。"""
        mime_type = str(mime_type).strip()
        if not mime_type:
            raise ValueError("mime_type 不能为空")
        if handler is not None and not callable(handler):
            raise TypeError("handler 必须可调用")
        if mime_type in self._handlers and not replace:
            raise ValueError(f"MIME 类型已注册: {mime_type!r}")
        self._handlers[mime_type] = handler

    def unregister(self, mime_type: str) -> bool:
        """注销 MIME 类型，重复注销安全返回 ``False``。"""
        key = str(mime_type).strip()
        if key not in self._handlers:
            return False
        self._handlers.pop(key, None)
        return True

    def accepts(self, mime_type: str) -> bool:
        """返回 MIME 类型是否已经注册。"""
        return str(mime_type).strip() in self._handlers

    def close(self) -> None:
        """解除事件过滤器并恢复目标控件原有拖放状态。"""
        target = self._target
        if target is None:
            return
        target.removeEventFilter(self)
        target.setAcceptDrops(self._was_accept_drops)
        self._target = None
        self._handlers.clear()
        self._set_drag_active(False)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is not self._target:
            return super().eventFilter(watched, event)
        event_type = event.type()
        if event_type in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            payload = self._payload_from_event(event)
            if payload is None:
                return super().eventFilter(watched, event)
            event.acceptProposedAction()
            self._set_drag_active(True)
            return True
        if event_type == QEvent.Type.DragLeave:
            self._set_drag_active(False)
            return True
        if event_type == QEvent.Type.Drop:
            payload = self._payload_from_event(event)
            if payload is None:
                return super().eventFilter(watched, event)
            handler = self._handlers.get(payload.mime_type)
            accepted = True
            if handler is not None:
                accepted = handler(payload) is not False
            if accepted:
                event.acceptProposedAction()
            else:
                event.ignore()
            self.payload_dropped.emit(payload, accepted)
            self._set_drag_active(False)
            return True
        return super().eventFilter(watched, event)

    def _payload_from_event(self, event: QEvent) -> DragDropPayload | None:
        mime_data = getattr(event, "mimeData", lambda: None)()
        if mime_data is None:
            return None
        for mime_type in self._handlers:
            if mime_data.hasFormat(mime_type):
                return DragDropPayload(
                    mime_type,
                    bytes(mime_data.data(mime_type)),
                )
        return None

    def _set_drag_active(self, active: bool) -> None:
        active = bool(active)
        if self._drag_active == active:
            return
        self._drag_active = active
        self.drag_state_changed.emit(active)
