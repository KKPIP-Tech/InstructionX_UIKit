# -*- coding: utf-8 -*-
"""仪表的交互控件。所有请求发往宿主，反馈通过外部快照更新。"""

from __future__ import annotations

from collections.abc import Mapping
from uuid import uuid4

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal

from .._instruments.base import DataInstrument
from .._instruments.channels import finite
from .._instruments.drawing import arc, bearing_distance, disc, ink, label, marker, pen, polar, ticks
from .._instruments.model import DataMap, Reading
from ..theme import T
from .button import Button


class TargetSelector(DataInstrument):
    """可编辑目标。实测来自传感器，草稿只发出单次请求，生效需要外部确认。"""

    target_requested = Signal(float, str, arguments=["value", "request_id"])
    _title = "C01"
    _fields = {"active": "float", "draft": "float", "measured": "float?", "unit": "str", "reference": "str", "request_id": "str?", "state": "str", "revision": "int?", "mode": "str?", "reason": "str?"}
    _defaults = {"minimum": 0, "maximum": 359, "step": 1, "wrap": True, "display_span": 180,
                 "read_only": False}
    _limits = {"step": (1.e-8, 1.e9), "display_span": (1.e-7, 1.e12)}
    _minimum = (260, 246)
    _preferred = (612, 306)
    _replies = ("accepted", "applied", "rejected", "timeout", "conflict")

    def __init__(self, parent=None, *, clock=None):
        self._draft = self._origin = self._pending = self._drag = None
        self._phase = "idle"
        self._buttons = ()
        super().__init__(parent, clock=clock)
        self._cancel = Button(parent=self)
        self._confirm = Button(variant="primary", parent=self)
        self._buttons = self._cancel, self._confirm
        self._confirm.clicked.connect(self.submit)
        self._cancel.clicked.connect(self.cancel_edit)
        self._retranslate()
        self._sync_controls()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.EnabledChange and self._buttons:
            self._sync_controls()

    def _validate_config(self, candidate):
        lo, hi, step = (candidate[k] for k in ("minimum", "maximum", "step"))
        if not lo < hi or hi-lo < step or (hi-lo)/step > 1e12:
            raise ValueError("请检查目标范围与步长")
        if candidate["wrap"] and abs((hi-lo)/step-round((hi-lo)/step)) > 1.e-6:
            raise ValueError("循环范围须按步长整分")

    def _configured(self, previous):
        if previous != self._config and self._phase == "editing":
            self.cancel_edit()
        self._sync_controls()

    def _retranslate(self):
        if self._buttons:
            primary = "submit_target" if self._phase == "editing" else "begin_edit"
            for button, key in zip(self._buttons, ("cancel_edit", primary)):
                button.setText(self._text(key))
                button.setAccessibleName(button.text())
        super()._retranslate()

    def _context(self):
        frame = self.data()
        mark = self._channels.readings["active"]
        return ((frame.meta.source, frame.meta.session) if frame is not None else None,
                mark.source, mark.session, self._value("unit", trusted=True),
                self._value("reference", trusted=True), self._value("revision"), self._value("mode"))

    def _editable(self):
        return (self.isEnabled() and not self._config["read_only"] and not self._pending
                and self._value("active", trusted=True) is not None
                and bool(self._value("unit", trusted=True)) and bool(self._value("reference", trusted=True))
                and self._value("state", trusted=True) in ("idle", "active", "editing", "ready", *self._replies))

    def _sync_controls(self):
        if self._buttons:
            self._cancel.setEnabled(self._phase == "editing")
            self._confirm.setEnabled(self._editable())
            self._confirm.setText(self._text("submit_target" if self._phase == "editing" else "begin_edit"))
            self._confirm.setAccessibleName(self._confirm.text())
            self.setToolTip(self._status())
        self._accessible()
        self.update()

    def set_data(self, payload: DataMap | Mapping | None) -> None:
        """接收完整状态。带 request_id 的回执仅匹配当前请求和同一来源会话。"""
        self._check_thread()
        if isinstance(payload, Mapping):
            unknown = payload.keys() - self._fields.keys()
            if unknown:
                raise TypeError(f"未知字段 {unknown}")
            def raw(key):
                value = payload.get(key)
                return value.value if isinstance(value, Reading) and value.quality == "valid" else (
                    None if isinstance(value, Reading) else value)
            state, request = raw("state"), raw("request_id")
            if not isinstance(state, str):
                state = None
            if request is not None and not isinstance(request, str):
                return
            if state in self._replies or request:
                if state not in (*self._replies, "pending") or not self._pending or request != self._pending:
                    return
                old = self.data()
                packet = payload if isinstance(payload, DataMap) else DataMap(payload)
                if (old.meta.source, old.meta.session) != (packet.meta.source, packet.meta.session):
                    return
                if any(not isinstance(raw(key), str) for key in ("unit", "reference")):
                    return
                if self._context()[3:5] != (raw("unit"), raw("reference")):
                    return
                prior_mode, revision = self._context()[-1], self._context()[-2]
                mode, number = raw("mode"), raw("revision")
                if (mode is not None and not isinstance(mode, str)) or mode != prior_mode:
                    return
                if number is not None and type(number) is not int:
                    return
                if revision != number and (state != "applied" or number is None or
                                           revision is not None and number < revision):
                    return
                if state != "applied":
                    payload = DataMap(dict(packet) | {"active": old.get("active")}, meta=packet.meta)
        super().set_data(payload)

    def _changed(self, previous):
        state = self._value("state", trusted=True)
        active = self._value("active", trusted=True)
        request = self._value("request_id", trusted=True)
        if self.data() is None:
            self._draft = self._origin = self._pending = self._drag = None
            self._phase = "idle"
        elif self._pending and request == self._pending and state in self._replies:
            if state == "applied" and active is None:
                self._phase = "conflict"
            else:
                self._phase = state
            if self._phase != "accepted":
                self._pending = self._draft = self._origin = self._drag = None
        elif self._origin and self._origin != (self._context(), active):
            self._draft = self._origin = self._pending = self._drag = None
            self._phase = "conflict"
        elif not self._pending and self._phase != "editing":
            incoming = self._value("draft", trusted=True)
            if state == "editing" and self._editable() and incoming is not None:
                self._phase = "editing"
                self._origin = self._context(), active
                self._draft = self._snap(incoming)
            else:
                self._phase = "idle"
        self._sync_controls()

    def request_id(self) -> str | None:
        """正在等待回执的请求号。收到 accepted 后继续保留到最终结果。"""
        return self._pending

    def draft(self) -> float | None:
        """当前未提交或待确认的草稿，取消后为空。"""
        return self._draft

    def edit_state(self) -> str:
        """本地的编辑、等待和反馈状态。"""
        return self._phase

    def _snap(self, value):
        lo, hi, step = (self._config[k] for k in ("minimum", "maximum", "step"))
        count = round((hi-lo)/step)
        index = round((value-lo)/step)
        if self._config["wrap"]:
            index %= count+1
        return float(min(hi, max(lo, lo+step*index)))

    def edit(self, value: float) -> None:
        """设置本地草稿。只读、数据无效或等待回执期间不会改变状态。"""
        self._check_thread()
        if not finite(value) or abs(value) > 1e100:
            raise ValueError("目标必须为有限实数")
        if self._editable():
            self._origin = self._context(), self._value("active")
            self._draft = self._snap(value)
            self._phase = "editing"
            self._sync_controls()

    def cancel_edit(self) -> None:
        """取消未提交的编辑。对已经交给宿主的请求没有撤回作用。"""
        self._check_thread()
        if self._phase == "editing":
            self._draft = self._drag = self._origin = None
            self._phase = "idle"
            self._sync_controls()

    def submit(self) -> None:
        """空闲时进入编辑。已有草稿时锁定并且只发出一次意图，宿主决定回执。"""
        self._check_thread()
        self.refresh_data()
        if not self._editable():
            return
        if self._phase != "editing":
            self.edit(self._value("active"))
            return
        if self._origin != (self._context(), self._value("active", trusted=True)):
            self.cancel_edit()
            return
        self._pending = uuid4().hex
        self._drag = None
        self._phase = "pending"
        self._sync_controls()
        self.target_requested.emit(self._draft, self._pending)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Down, Qt.Key_Right, Qt.Key_Up):
            if self._editable():
                start = self._draft if self._draft is not None else self._value("active")
                sign = -1 if key in (Qt.Key_Left, Qt.Key_Down) else 1
                self.edit(start+sign*self._config["step"])
        elif key in (Qt.Key_Enter, Qt.Key_Return):
            if not event.isAutoRepeat():
                self.submit()
        elif key == Qt.Key_Escape:
            self.cancel_edit()
        else:
            super().keyPressEvent(event)

    def _layout(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        wide = area.width() >= 474
        panel = area.adjusted(area.width()*.52 if wide else 0, 0, 0, 0)
        radius = min((panel.x()-gap*3)/2, area.height()*.64) if wide else 0
        center = QPointF((panel.x()+gap)/2, area.center().y()+radius*.42)
        return panel, center, radius

    def resizeEvent(self, event):
        super().resizeEvent(event)
        panel = self._layout()[0]
        gap = T("layout.inline.gap")
        for i, button in enumerate(self._buttons):
            w = (panel.width()-gap)/2
            button.setGeometry(round(panel.x()+i*(w+gap)), round(panel.bottom()-button.height()),
                               round(w), button.height())

    def _from_pointer(self, point):
        _, center, radius = self._layout()
        if radius and self._editable():
            angle, distance = bearing_distance(center, point)
            signed = (angle+180)%360-180
            if self._drag is not None or (abs(signed) <= 90 and .3*radius <= distance <= radius*1.24):
                self._drag = True
                self.edit(self._value("active")+max(-90, min(90, signed))*self._config["display_span"]/180)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._from_pointer(event.position())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag and event.buttons() & Qt.LeftButton:
            self._from_pointer(event.position())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag = None
        super().mouseReleaseEvent(event)

    def _suspend(self):
        self._drag = None
        super()._suspend()

    def _angle(self, value):
        diff = value - self._value("active", trusted=True)
        if self._config["wrap"]:
            period = self._config["maximum"]-self._config["minimum"]+self._config["step"]
            diff = (diff+period/2)%period-period/2
        return max(-90., min(90., diff*180/self._config["display_span"]))

    def _number(self, value):
        if value is None:
            return self._text("blank")
        unit = self._value("unit") or ""
        ref = self._value("reference") or ""
        if unit == "deg":
            return f"{value:g}"+self._text("unit.deg", "°")+" "+ref
        return f"{value:g} {unit} {ref}".strip()

    def _status(self):
        if self._pending:
            return self._text("target_"+self._phase)+" · "+self._pending
        if self._phase in ("rejected", "timeout", "conflict"):
            return self._text("target_"+self._phase)+" "+(self._value("reason") or "")
        if not self._editable():
            for field in ("active", "reference", "unit", "state"):
                if self.quality(field) != "valid":
                    return self._name(field)+" "+self._text(self.quality(field))
            return self._text("target_locked")
        return self._text("target_"+self._phase)

    def _summary(self):
        return " · ".join([*(self._name(k)+" "+self._number(self._draft if k == "draft" else self._value(k))
                              for k in ("measured", "active", "draft")), self._status()])

    def _draw(self, p, area):
        panel, center, radius = self._layout()
        active = self._value("active", trusted=True)
        if radius > 2 and active is not None:
            arc(p, center, radius, -90, 180, "instrument.grid")
            ticks(p, center, radius, -90, 180, 36, 6)
            for i in range(-3, 4):
                value = self._snap(active+i*self._config["display_span"]/6)
                label(p, disc(polar(center, radius*.77, i*30), 22), f"{value:g}", "text.secondary", "sm")
            measured = self._value("measured", trusted=True)
            if measured is not None:
                p.setPen(pen("text.primary", 2.5))
                p.drawLine(center, polar(center, radius*.95, self._angle(measured)))
            marker(p, center, 0, radius-4, 6, hollow=True)
            if self._draft is not None:
                angle = self._angle(self._draft)
                arc(p, center, radius, 0, angle, "instrument.draft", 4)
                p.setBrush(ink("instrument.draft"))
                p.setPen(pen("bg.base"))
                p.drawEllipse(disc(polar(center, radius, angle), 6))
            label(p, QRectF(0, center.y()+16, panel.x(), 36), self._number(self._draft),
                  "instrument.draft", "title.lg", weight="semibold")
        height = (panel.height()-78)/3
        for i, (key, role) in enumerate((("measured", "text.primary"), ("active", "instrument.selected"),
                                         ("draft", "instrument.draft"))):
            row = QRectF(panel.x(), panel.y()+i*height, panel.width(), height)
            value = self._draft if key == "draft" else self._value(key)
            text = self._number(value)
            if key != "draft" and self.quality(key) != "valid":
                text = self._text(self.quality(key))
            label(p, row.adjusted(0, 0, -row.width()*.64, 0), self._name(key), "text.secondary", align=Qt.AlignLeft)
            label(p, row.adjusted(row.width()*.36, 0, 0, 0), text, role, "title.lg",
                  align=Qt.AlignRight, weight="semibold")
        status = QRectF(panel.x(), panel.y()+3*height, panel.width(), 38)
        label(p, status, self._status(), "text.secondary", "sm", align=Qt.AlignLeft)
