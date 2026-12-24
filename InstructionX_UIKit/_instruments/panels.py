# -*- coding: utf-8 -*-
"""固定表位的组合显示。子表只接收当前帧，各自独立判定通道时效。"""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import QEvent, QRect, QRectF, Qt, Signal

from ..theme import T
from .base import PanelInstrument
from .drawing import ink, label, pen
from .model import Reading


class Mosaic(PanelInstrument):
    """共享一次输入发布的多个原生表位。方向键检查，回车放大，Esc 还原。"""

    focus_changed = Signal(str, arguments=["instrument"])
    _instruments = {}
    _preferred = (960, 600)
    _minimum = (640, 400)
    _columns = 3

    def __init__(self, parent=None, *, clock=None):
        self._parts = {}
        self._current = next(iter(self._instruments))
        self._zoomed = None
        self._slots = {}
        super().__init__(parent, clock=clock)
        for key, cls in self._instruments.items():
            child = cls(self, clock=self._clock)
            child.setFocusPolicy(Qt.NoFocus)
            child.installEventFilter(self)
            child.setObjectName("instrument_" + key)
            self._parts[key] = child
        self._arrange()

    def instrument(self, key: str):
        """按帧字段读取固定子表，可在此配置其外观。请通过整帧入口更新观测。"""
        return self._parts[key]

    def focused_instrument(self) -> str:
        """当前检查的子表名称。"""
        return self._current

    def set_focus_instrument(self, key: str) -> None:
        """移动检查焦点并保留同一快照。"""
        self._check_thread()
        if key not in self._parts:
            raise KeyError(key)
        if self._current != key:
            self._current = key
            if self._zoomed:
                self._zoomed = key
                self._arrange()
            self._accessible()
            self.update()
            self.focus_changed.emit(key)

    def _summary(self):
        if not self._parts:
            return super()._summary()
        child = self._parts[self._current]
        return child._title_text() + " · " + child._summary()

    def set_frame(self, payload) -> None:
        """同一次更新替换全部表位。子字段名先校验，避免输入错误引起半幅刷新。"""
        self._check_thread()
        if isinstance(payload, Mapping):
            for key, child in self._parts.items():
                fields = payload.get(key)
                if isinstance(fields, Mapping):
                    unknown = fields.keys() - child._fields.keys()
                    if unknown:
                        raise TypeError(f"{key} 包含未知字段 {unknown}")
        super().set_frame(payload)

    def _child_payload(self, key):
        fields = self._value(key)
        state = self.quality(key)
        if fields is None:
            if state == "missing":
                return None
            child = self._parts[key]
            return {k: Reading(quality=state) for k in child._fields}
        return fields

    def _changed(self, previous):
        for key, child in self._parts.items():
            child._publish(self._child_payload(key))

    def _sync(self, now, previous, published):
        super()._sync(now, previous, published)
        if not published:
            for child in self._parts.values():
                child.refresh_data()
        self._reconcile()

    def _reconcile(self):
        """嵌套通道可能拒绝旧包，公开帧查询反映最终接受的同一组读数。"""
        frame = self.frame()
        if frame is None:
            return
        accepted = {key: child._channels.packet for key, child in self._parts.items()
                    if child._channels.packet is not None and self._value(key) is not None
                    and not isinstance(frame.get(key), Reading)}
        if accepted and any(frame.get(key) is not value for key, value in accepted.items()):
            self._channels.packet = type(frame)(dict(frame) | accepted, meta=frame.meta)

    def reset_stream(self) -> None:
        """清除组合和子表的排序历史。表位与查看选择保持不变。"""
        self._check_thread()
        for child in self._parts.values():
            child.reset_stream()
        super().reset_stream()

    def set_reduced_motion(self, reduced: bool) -> None:
        """同步关闭或开启支持动画的子表过渡。"""
        for child in self._parts.values():
            if hasattr(child, "set_reduced_motion"):
                child.set_reduced_motion(reduced)

    def activate_session(self, source: str, session: str, channel: str = "") -> None:
        """向所有子表同步指定通道的会话。"""
        super().activate_session(source, session, channel)
        for child in self._parts.values():
            child.activate_session(source, session, channel)

    def _configured(self, previous):
        if not self._config.get("zoomable"):
            self._zoomed = None
        self._arrange()

    def _rects(self):
        w, h = self.width(), self.height()
        cols = self._columns
        rows = (len(self._parts)+cols-1)//cols
        for i, key in enumerate(self._parts):
            x, y = i%cols, i//cols
            yield key, QRect(round(x*w/cols), round(y*h/rows),
                             round((x+1)*w/cols)-round(x*w/cols),
                             round((y+1)*h/rows)-round(y*h/rows))

    def _arrange(self):
        self._slots = dict(self._rects())
        head = 24 if self._config.get("show_labels", False) else 0
        for key, child in self._parts.items():
            active = not self._zoomed or self._zoomed == key
            if active:
                box = self.rect() if self._zoomed else self._slots[key]
                child.setGeometry(box.adjusted(3, head+3, -3, -3))
            child.setVisible(active)
        self.update()

    def resizeEvent(self, event):
        self._arrange()
        super().resizeEvent(event)

    def _move_focus(self, key):
        order = tuple(self._parts)
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -self._columns, Qt.Key_Down: self._columns}[key]
        self.set_focus_instrument(order[(order.index(self._current) + step) % len(order)])

    def _toggle_zoom(self):
        self._zoomed = None if self._zoomed else self._current
        self._arrange()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            for key, child in self._parts.items():
                if obj is child:
                    self.setFocus(Qt.MouseFocusReason)
                    self.set_focus_instrument(key)
                    break
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
            self._move_focus(key)
        elif key == Qt.Key_Escape:
            if self._zoomed:
                self._toggle_zoom()
            elif self._parts[self._current]._details:
                self._parts[self._current].keyPressEvent(event)
            else:
                super().keyPressEvent(event)
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            if self._config.get("zoomable") and not event.isAutoRepeat():
                self._toggle_zoom()
            else:
                self._parts[self._current].keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    def _draw(self, p, area):
        for key, box in self._slots.items():
            if self._zoomed and key != self._zoomed:
                continue
            rect = QRectF(self.rect() if self._zoomed else box)
            focused = self.hasFocus() and self._current == key
            p.setPen(pen("focus" if focused else "border", 1.5 if focused else 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(rect.adjusted(1.5, 1.5, -1.5, -1.5))
            if self._config.get("show_labels"):
                head = QRectF(rect.x()+3, rect.y()+3, rect.width()-6, 23)
                p.fillRect(head, ink("primary.subtle" if focused else "bg.subtle"))
                label(p, head.adjusted(T("layout.inline.gap"), 0, 0, 0), self._name(key),
                      "primary" if focused else "text.secondary", "sm", align=Qt.AlignLeft, weight="medium")
