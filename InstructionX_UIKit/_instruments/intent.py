# -*- coding: utf-8 -*-
"""本地编辑与带编号的意图。只有宿主回报的新快照能改变权威值。"""

from collections.abc import Mapping
from uuid import uuid4

from PySide6.QtCore import Qt

from .model import DataMap, Reading


class IntentEditor:
    """按来源、会话、编辑对象和有效值锁定一次交互。"""

    def __init__(self, parent=None, *, clock=None):
        self._pending = None
        self._origin = None
        self._draft = None
        self._phase = "idle"
        self._reason = ""
        super().__init__(parent, clock=clock)

    def request_id(self) -> str | None:
        """查询当前请求号。宿主收到意图时读取并随回执原样传回。"""
        return self._pending

    def draft(self):
        """正在编辑或等待回执的值，尚未开始编辑时为 None。"""
        return self._draft

    def edit_state(self) -> str:
        """读取编辑、待确认、只读、已完成或失败状态。"""
        if self._phase == "idle" and not self._can_edit():
            return "locked"
        return self._phase

    def _status(self):
        return " · ".join(filter(None, (self._text("target_"+self.edit_state()), self._reason)))

    def _context(self):
        packet = self._channels.packet
        if packet is None:
            return None
        meta = packet.meta
        def identity(field):
            item = self._channels.readings[field]
            return (item.source, item.session, item.channel, item.reference, item.unit,
                    self._value(field, trusted=True))
        return (meta.source, meta.channel, meta.session, *(identity(k) for k in self._context_fields()))

    def _configured(self, previous):
        if self._config != previous and self._origin is not None:
            self._finish("conflict")
        self._accessible()

    def _changed(self, previous):
        super()._changed(previous)
        if self._channels.packet is None:
            self._finish("idle")
        elif self._origin is not None and (self._context() != self._origin or not self._available()):
            self._finish("conflict")
        elif self._phase in ("applied", "conflict", "rejected", "timeout") and previous is not self._channels.packet:
            self._finish("idle")

    def _finish(self, phase, reason=""):
        self._pending = self._origin = self._draft = None
        self._phase, self._reason = phase, reason
        self._accessible()
        self.update()

    def _can_edit(self):
        return (self.isEnabled() and not self._config.get("read_only") and self._pending is None
                and self._available())

    def _stage(self, value):
        if self._can_edit() and value is not None:
            self._origin = self._context()
            self._draft = value
            self._phase, self._reason = "editing", ""
            self._accessible()
            self.update()

    def cancel_edit(self) -> None:
        """取消尚未提交的草稿，等待回执期间不撤销已经发出的意图。"""
        self._check_thread()
        if self._phase == "editing":
            self._finish("idle")

    def submit(self) -> None:
        """只发送一次当前有效草稿。信号接收者可以同步读取 request_id。"""
        self._check_thread()
        self.refresh_data()
        if self._draft is None or not self._can_edit() or self._context() != self._origin:
            return
        self._pending = uuid4().hex
        self._phase = "pending"
        self._accessible()
        self.update()
        self._send(self._draft)

    def resolve_request(self, request_id: str, state: str, payload: Mapping | None = None, *,
                        reason: str = "") -> bool:
        """处理匹配回执。accepted 只确认收件，applied 需携带同来源的完整新快照。

        rejected、timeout、conflict 结束本次编辑并保留原生效值。过时回执返回 False。
        """
        self._check_thread()
        self.refresh_data()
        if not self._pending or request_id != self._pending:
            return False
        if not isinstance(reason, str) or state not in ("accepted", "applied", "rejected", "timeout", "conflict"):
            raise ValueError("回执状态或原因不合法")
        if state == "accepted":
            self._phase = state
            self._accessible()
            self.update()
            return True
        if state == "applied":
            if not isinstance(payload, Mapping):
                raise TypeError("生效回执需要完整快照")
            packet = payload if isinstance(payload, DataMap) else self._payload(payload)
            meta = packet.meta
            if ((meta.source, meta.channel, meta.session) != self._origin[:3]
                    or meta.received(self._now()).status(self._now()) != "valid"):
                return False

            for key in self._context_fields():
                before = self._channels.packet.get(key)
                after = packet.get(key)
                def identity(value):
                    return (value.source, value.session, value.channel, value.reference, value.unit) if (
                        isinstance(value, Reading)) else ("", "", "", "", "")
                if identity(before) != identity(after):
                    return False

            def supplied(key):
                item = packet.get(key)
                if isinstance(item, Reading):
                    return item.value if item.received(self._now()).status(self._now()) == "valid" else None
                return item

            if not self._matches_applied(supplied):
                return False
            # 走原始快照入口和序号门禁。旧包被拒收时保留待回执状态。
            previous = self._channels.packet
            origin = self._origin
            self._origin = None
            try:
                self._publish(packet)
            finally:
                if self._pending == request_id:
                    self._origin = origin
            if self._channels.packet is previous or self._pending != request_id:
                return False
            if not self._matches_applied(lambda key: self._value(key, trusted=True)):
                self._finish("conflict")
                return False
        self._finish(state, reason)
        return True

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Enter, Qt.Key_Return):
            if not event.isAutoRepeat():
                self.submit()
        elif key == Qt.Key_Escape and self._draft is not None:
            self.cancel_edit()
        else:
            super().keyPressEvent(event)

    def _summary(self):
        return " · ".join(filter(None, (super()._summary(), self._status(),
                             str(self._draft) if self._draft is not None else "")))
