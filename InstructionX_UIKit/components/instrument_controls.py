# -*- coding: utf-8 -*-
"""仪表的交互控件。所有请求发往宿主，反馈通过外部快照更新。"""

from __future__ import annotations

from collections.abc import Mapping
from uuid import uuid4
from datetime import timezone

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal

from .._instruments.base import DataInstrument
from .._instruments.layers import DataLayer
from .._instruments.zones import zone as _zone
from .._instruments.channels import finite, member, sequence
from .._instruments.indexed import IndexedSelection, RecordRows
from .._instruments.readouts import readout
from .._instruments.drawing import arc, bearing_distance, clipped, disc, ink, label, marker, pen, polar, ticks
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
            self.setToolTip(self._status())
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


class AlertList(RecordRows, DataInstrument):
    """按编号跟踪源告警。确认和解除是两个独立时间，来源中断不制造解除事件。"""

    ack_requested = Signal(str, arguments=["event_id"])
    event_changed = Signal(str, str, str, arguments=["event_id", "old", "new"])
    event_selected = Signal(str, arguments=["event_id"])
    _title = "C02"
    _fields = {"events": "record[]"}
    _defaults = {"sort_by": "priority", "show_cleared": True}
    _choices = {"sort_by": ("priority", "time", "input")}
    _id_column = "events"
    _selection_signal = "event_selected"
    _priority = ("critical", "warning", "caution", "info")
    _compact_width = 524
    _foot_height = 66

    def __init__(self, parent=None, *, clock=None):
        self._states = {}
        self._waiting = set()
        self._ack = None
        super().__init__(parent, clock=clock)
        self._ack = Button(variant="primary", parent=self)
        self._ack.clicked.connect(self.request_ack)
        self._retranslate()
        self._sync_ack()

    def _retranslate(self):
        if self._ack is not None:
            self._ack.setText(self._text("ack_request"))
            self._ack.setAccessibleName(self._ack.text())
        super()._retranslate()

    def _ordered(self):
        keys = [key for key in self._index
                if self._config["show_cleared"] or self._at(key, "cleared", "datetime")[0] is None]
        order = self._config["sort_by"]
        if order == "input":
            return tuple(keys)
        def compare(k):
            level = self._row_text(k, "level")
            priority = self._priority.index(level) if level in self._priority else len(self._priority)
            at, _ = self._at(k, "raised", "datetime")
            return (priority if order == "priority" else 0, at is None, at)
        return tuple(sorted(keys, key=compare))

    def _changed(self, previous):
        super()._changed(previous)
        if self.data() is None:
            self._waiting.clear()
            self._states.clear()
        elif self.quality("events") == "valid":
            changes = []
            states = {}
            for key in self._index:
                state = self._row_text(key, "state")
                stamp = (state, self._at(key, "ack", "datetime")[0],
                         self._at(key, "cleared", "datetime")[0], self._row_text(key, "source"))
                states[key] = stamp
                old = self._states.get(key)
                if old != stamp:
                    self._waiting.discard(key)
                    changes.append((key, old[0] if old else "", state))
            self._states = states
            self._waiting.intersection_update(states)
            for change in changes:
                self.event_changed.emit(*change)
        self._sync_ack()
        self._accessible()

    def _selection_changed(self, key):
        self._sync_ack()
        super()._selection_changed(key)

    def _sync_ack(self):
        if self._ack is None:
            return
        key = self.selected_id()
        available = key in self._ordered() and key not in self._waiting
        if available:
            available = (self._at(key, "ack", "datetime")[1] == "missing"
                         and self._at(key, "raised", "datetime")[1] == "valid"
                         and self._at(key, "source", "str")[1] == "valid")
        self._ack.setEnabled(available)

    def request_ack(self) -> None:
        """请求宿主确认当前事件。需要宿主更新 ack，按钮本身不会改写事件。"""
        self._check_thread()
        self.refresh_data()
        key = self._selected
        if self._ack.isEnabled() and key:
            self._waiting.add(key)
            self._sync_ack()
            self._accessible()
            self.update()
            self.ack_requested.emit(key)

    def release_ack(self, key: str) -> None:
        """在确认失败后显式解除请求锁，不会更改事件的来源或确认时刻。"""
        self._check_thread()
        self._waiting.discard(key)
        self._sync_ack()
        self._accessible()
        self.update()

    def _timestamp(self, key, field):
        value, state = self._at(key, field, "datetime")
        if value:
            return value.astimezone(timezone.utc).strftime("%H:%M:%S")
        if state != "missing" or field == "raised":
            return self._text(state)
        if field == "ack":
            return self._text("ack_wait" if key in self._waiting else "ack_needed")
        return self._text("not_cleared")

    def _level(self, key):
        level = self._row_text(key, "level")
        return self._text("alert_"+level) if level in self._priority else level

    def _heading(self):
        return self._title_text()+" · "+self._text("unit.UTC", "UTC")

    def _summary(self):
        key = self._selected
        if key not in self._index:
            return self._text(self.quality("events")) if self.quality("events") != "valid" else self._text("empty")
        return " · ".join((key, self._level(key), self._row_text(key, "source"), self._row_text(key, "title"),
                           self._timestamp(key, "raised"), self._timestamp(key, "ack"),
                           self._timestamp(key, "cleared"), self._row_text(key, "state")))

    def _draw_row(self, p, row, key, selected):
        level = self._row_text(key, "level")
        role = {"critical": "danger", "warning": "instrument.draft",
                "caution": "instrument.selected"}.get(level, "instrument.actual")
        p.fillRect(QRectF(row.x(), row.y()+4, 4, row.height()-8), ink(role))
        row = row.adjusted(10, 0, 0, 0)
        w, h = row.width(), row.height()
        title = self._row_text(key, "title")
        source = self._row_text(key, "source")
        stamps = [self._timestamp(key, field) for field in ("raised", "ack", "cleared")]
        if w < self._compact_width:
            line = QRectF(row.x(), row.y(), w, h/2)
            label(p, line, " · ".join((self._level(key), key, title)), "text.primary", align=Qt.AlignLeft)
            label(p, line.translated(0, h/2), "    ".join(stamps), "text.secondary", "sm", align=Qt.AlignLeft)
            return
        label(p, QRectF(row.x(), row.y(), w*.14, h), self._level(key), role, weight="medium")
        head = QRectF(row.x()+w*.15, row.y(), w*.36, h*.5)
        label(p, head, title, align=Qt.AlignLeft, weight="medium")
        label(p, head.translated(0, head.height()), key+" · "+source, "text.secondary", "sm", align=Qt.AlignLeft)
        for i, stamp in enumerate(stamps):
            cell = QRectF(row.x()+w*(.52+i*.16), row.y(), w*.16, h/2)
            label(p, cell, self._text(("raised_at", "acked_at", "cleared_at")[i]), "text.secondary", "sm")
            label(p, cell.translated(0, h/2), stamp, weight="medium")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        gap = T("layout.inline.gap")
        width = min(self.width()//2, max(108, self._ack.sizeHint().width()))
        self._ack.setGeometry(self.width()-width-gap, self.height()-self._foot_height//2-self._ack.height()//2,
                              width, self._ack.height())

    def _draw_footer(self, p, box):
        row = box.adjusted(0, 0, -self._ack.width()-T("layout.inline.gap"), 0)
        key = self._selected
        if self._expanded:
            top = row.adjusted(0, 0, 0, -row.height()/2)
            label(p, top, key+" · "+self._row_text(key, "source")+" · "+self._row_text(key, "state"),
                  align=Qt.AlignLeft, weight="semibold")
            label(p, top.translated(0, top.height()), self._row_text(key, "title"),
                  "text.secondary", "sm", align=Qt.AlignLeft)
        else:
            label(p, row, key+" · "+self._timestamp(key, "ack"), "text.secondary", align=Qt.AlignLeft)


class GnssStatus(IndexedSelection, DataInstrument):
    """天顶在盘心，地平线在外圈。定位模式、完整性和统计值均由解算来源提供。"""

    satellite_selected = Signal(str, arguments=["sat_id"])
    _title = "C03"
    _fields = {"fix": "str", "used": "int", "accuracy": "m?", "correction": "str",
               "integrity": "str", "satellites": "record[]?"}
    _defaults = {"show_sky": True, "show_unused": True}
    _id_column = "satellites"
    _record_key = "id"
    _selection_signal = "satellite_selected"
    _preferred = (600, 322)
    _minimum = (268, 230)

    def _identifiers(self):
        for key, i in super()._identifiers():
            item = self._value("satellites")[i]
            used = member(item.get("used"), "bool", self._now(), trusted=True)[0]
            if self._config["show_unused"] or used:
                yield key, i

    def _configured(self, previous):
        self._changed(None)
        self._accessible()

    def _sky(self):
        gap = T("layout.inline.gap")
        region = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        edge = min(region.width()*.48, region.height()) if self._config["show_sky"] and self.width() >= 492 else 0
        center = QPointF(region.x()+edge/2, region.center().y())
        return center, max(0., edge/2-32), region.adjusted(edge+gap if edge else 0, 0, 0, 0)

    def satellite_position(self, key: str) -> QPointF | None:
        """取得盘上卫星的逻辑坐标。无有效方位、仰角或天空图时返回 None。"""
        angle, a = self._at(key, "az", "deg")
        elevation, e = self._at(key, "el", "deg")
        center, radius, _ = self._sky()
        if not radius or a != "valid" or e != "valid" or not 0 <= elevation <= 90:
            return None
        return polar(center, radius*(90-elevation)/90, angle)

    def _selected_info(self):
        key = self._selected
        if key is None:
            return self._text(self.quality("satellites") if self.quality("satellites") != "valid" else "empty")
        used, state = self._at(key, "used", "bool")
        usage = self._text("in_solution" if used else "excluded") if state == "valid" else self._text(state)
        return " · ".join((key, self._text("sv_az")+" "+self._cell(key, "az", "deg"),
                           self._text("sv_el")+" "+self._cell(key, "el", "deg"), usage))

    def _summary(self):
        return super()._summary() + " · " + self._selected_info()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            hits = []
            for key in self._index:
                point = self.satellite_position(key)
                if point is not None:
                    distance = (event.position()-point).manhattanLength()
                    if distance < self._hit_size()*.72:
                        hits.append((distance, key))
            if hits:
                self.set_selected_id(min(hits)[1])
                return
            if event.position().y() > self.height()-self._hit_size()-8:
                self._step(1)
                return
        DataInstrument.mousePressEvent(self, event)

    def _draw(self, p, area):
        center, radius, region = self._sky()
        if radius:
            p.setBrush(ink("bg.muted"))
            p.setPen(pen("border.strong"))
            p.drawEllipse(disc(center, radius))
            for angle, key in enumerate(("north", "east", "south", "west")):
                label(p, disc(polar(center, radius+24, angle*90), 12), self._text(key), "text.secondary",
                      "sm", weight="semibold")
            p.setPen(pen("border.strong"))
            p.setBrush(Qt.NoBrush)
            for fraction in (1/3, 2/3):
                p.drawEllipse(disc(center, radius*fraction))
            for angle in range(0, 360, 45):
                p.drawLine(center, polar(center, radius, angle))
            for key in sorted(self._index, key=lambda k: k == self._selected):
                pos = self.satellite_position(key)
                if pos is None:
                    continue
                used = self._at(key, "used", "bool")[0]
                p.setBrush(ink("instrument.actual" if used else "bg.base"))
                p.setPen(pen("instrument.actual" if used else "text.secondary", 1.5))
                p.drawEllipse(disc(pos, 13))
                label(p, disc(pos, 12), key, "bg.base" if used else "text.secondary", "sm", weight="medium")
                if self._selected == key:
                    p.setBrush(Qt.NoBrush)
                    p.setPen(pen("instrument.draft", 2))
                    p.drawEllipse(disc(pos, 17))
        foot = max(34, self._hit_size())
        h = (region.height()-foot)/3
        for i, key in enumerate(("fix", "accuracy", "used", "correction", "integrity")):
            w = region.width() if i == 4 else region.width()/2
            box = QRectF(region.x()+w*(i%2), region.y()+i//2*h, w, h)
            value = self._format(key)
            if key == "used" and self._value(key) is not None:
                count = len(sequence(self._value("satellites")))
                if count:
                    value += " / "+str(count)
            if key == "integrity" and value in ("valid", "invalid", "suspect", "missing", "stale"):
                value = self._text(value)
            readout(self, p, box, key, value=value, wide=True,
                    role="instrument.actual" if key == "accuracy" else "text.primary")
        box = QRectF(region.x(), region.bottom()-foot, region.width(), foot)
        p.fillRect(box, ink("primary.subtle"))
        label(p, box, "‹  "+self._selected_info()+"  ›", "text.primary", "sm", weight="medium")


class SourceStatus(RecordRows, DataInstrument):
    """按通道显示来源、接收时已有的时龄和时限。回放时使用宿主的单调时钟。"""

    channel_selected = Signal(str, arguments=["key"])
    _title = "C04"
    _fields = {"channels": "record[]"}
    _defaults = {"age_span": 6, "show_previous": True, "advance_age": False}
    _limits = {"age_span": (.001, 1e8)}
    _id_column = "channels"
    _record_key = "key"
    _selection_signal = "channel_selected"

    def __init__(self, parent=None, *, clock=None):
        self._received = None
        self._supplied = None
        self._observations = {}
        super().__init__(parent, clock=clock)

    def _configured(self, previous):
        super()._configured(previous)
        self._schedule(self._now())
        self.update()

    def _changed(self, previous):
        if self._supplied is not self.data():
            self._supplied = self.data()
            stamp = self._channels.readings["channels"].received_at
            self._received = stamp if stamp is not None else self._now()
        super()._changed(previous)

    def _sync(self, now, previous, published):
        super()._sync(now, previous, published)
        states = {k: self.channel_state(k) for k in self._index}
        if states != self._observations or published:
            self._observations = states
            self._accessible()
            self.update()
        elif self._config["advance_age"]:
            self.update()

    def _schedule(self, now):
        super()._schedule(now)
        if not self._config["advance_age"] or not self._running() or self._received is None:
            return
        deadlines = []
        for key in self._index:
            age, ttl = self._times(key, now)
            if age is None or ttl is None:
                continue
            if self._row_text(key, "state") in ("valid", "suspect") and age < ttl:
                deadlines.append(ttl-age)
        if deadlines:
            delay = max(1, round(min(.2, min(deadlines))*1000))
            if not self._expiry.isActive() or self._expiry.remainingTime() > delay:
                self._expiry.start(delay)

    def _times(self, key, now):
        age, a = self._at(key, "age", "s")
        ttl, t = self._at(key, "ttl", "s")
        if a != "valid" or t != "valid" or age < 0 or ttl < 0 or self._received is None:
            return None, None
        return (age+max(0., now-self._received) if self._config["advance_age"] else age), ttl

    def channel_state(self, key: str) -> str:
        """按来源状态、时龄和时限返回指定通道的当前质量。"""
        if key not in self._index:
            return self.quality("channels") if self.quality("channels") != "valid" else "missing"
        state = self._row_text(key, "state", "missing")
        if state not in ("valid", "suspect", "missing", "stale", "invalid"):
            return "invalid"
        if state in ("missing", "stale", "invalid"):
            return state
        age, ttl = self._times(key, self._now())
        if age is None:
            return "invalid"
        return "stale" if age >= ttl else state

    def _time_text(self, key):
        age, ttl = self._times(key, self._now())
        if age is None:
            return self._text("blank")
        return f"{age:.1f} / {ttl:g} "+self._text("unit.s")

    def _reason(self, key):
        reason = self._row_text(key, "reason", "")
        previous = self._row_text(key, "previous", "")
        if previous and self._config["show_previous"]:
            reason = " · ".join(filter(None, (reason, self._text("previous_source")+" "+previous)))
        return reason

    def _summary(self):
        key = self._selected
        if key is None:
            return super()._summary()
        return " · ".join(filter(None, (key, self._row_text(key, "device"), self._time_text(key),
                                        self._text(self.channel_state(key)), self._reason(key))))

    def _draw_row(self, p, row, key, selected):
        w = row.width()
        state = self.channel_state(key)
        role = "instrument.actual" if state == "valid" else "instrument.draft"
        name = key+" · "+self._row_text(key, "device")
        if w < self._compact_width:
            top = row.adjusted(0, 0, 0, -row.height()/2)
            label(p, top, name, align=Qt.AlignLeft, weight="semibold")
            label(p, top.translated(0, top.height()), self._time_text(key)+" · "+self._text(state),
                  role, align=Qt.AlignLeft)
            return
        label(p, row.adjusted(0, 0, -w*.73, 0), name, align=Qt.AlignLeft, weight="medium")
        strip = QRectF(row.x()+w*.28, row.center().y()-4, w*.34, 8)
        p.fillRect(strip, ink("border.strong"))
        age, ttl = self._times(key, self._now())
        if age is not None:
            span = self._config["age_span"]
            bar = min(1., age/span)*strip.width()
            limit = min(1., ttl/span)*strip.width()
            p.fillRect(QRectF(strip.x(), strip.y(), bar, strip.height()), ink(role))
            if ttl <= span:
                p.setPen(pen("text.primary", 2))
                x = strip.x()+limit
                p.drawLine(QPointF(x, strip.y()-5), QPointF(x, strip.bottom()+5))
        label(p, row.adjusted(w*.63, 0, -w*.15, 0), self._time_text(key), role, weight="medium")
        label(p, row.adjusted(w*.85, 0, 0, 0), self._text(state), role, align=Qt.AlignRight)

    def _draw_footer(self, p, box):
        key = self._selected
        label(p, box, self._summary() if self._expanded else key+"  "+self._reason(key),
              "text.secondary", "sm", align=Qt.AlignLeft)


class ReplayTimeline(DataInstrument):
    """多轨时间轴。按钮和拖动仅发送意图，宿主负责发布同一回放时钟的结果。"""

    playback_requested = Signal(str, float, arguments=["action", "value"])
    _title = "C09"
    _fields = {"duration": "s", "cursor": "s", "rate": "float", "paused": "bool",
               "tracks": "str[]", "gaps": "record[]", "markers": "s[]"}
    _defaults = {"snap_to_events": True, "show_gaps": True, "rates": (.5, 1., 2., 4.)}
    _preferred = (680, 264)
    _minimum = (268, 208)

    def __init__(self, parent=None, *, clock=None):
        self._preview = None
        self._origin = None
        self._buttons = ()
        self._tracks = ()
        self._breaks = {}
        self._markers = ()
        super().__init__(parent, clock=clock)
        self._buttons = tuple(Button(variant=v, parent=self)
                              for v in ("default", "primary", "default", "text"))
        for button in self._buttons:
            button.clicked.connect(self._button)
        self._retranslate()

    def _validate_config(self, candidate):
        rates = candidate["rates"]
        if (not isinstance(rates, tuple) or not rates or len(rates) > 32
                or not all(finite(rate) and 0 < rate <= 1000 for rate in rates)):
            raise ValueError("倍速必须为正数，最多设置 32 档")

    def _span(self):
        duration = self._value("duration", trusted=True)
        return duration if duration is not None and 0 < duration <= 1e12 else None

    def _position(self):
        cursor = self._value("cursor", trusted=True)
        return cursor if cursor is not None and self._span() and 0 <= cursor <= self._span() else None

    def _changed(self, previous):
        end = self._span()
        now = self._now()
        def values(key, kind):
            for item in sequence(self._value(key, trusted=True)):
                value, _ = member(item, kind, now, trusted=True)
                if value is not None:
                    yield value
        tracks = tuple(filter(None, values("tracks", "str")))
        self._tracks = tracks if len(set(tracks)) == len(tracks) else ()
        self._markers = tuple(sorted(set(t for t in values("markers", "s") if end and 0 <= t <= end)))
        self._breaks = {key: [] for key in self._tracks}
        for row in sequence(self._value("gaps", trusted=True)):
            if not isinstance(row, Mapping) or not end:
                continue
            key, start, stop = (member(row.get(k), typ, now, trusted=True)[0]
                                for k, typ in (("track", "str"), ("start", "s"), ("end", "s")))
            if key in self._breaks and None not in (start, stop) and 0 <= start < stop <= end:
                self._breaks[key].append((start, stop))
        meta = self.data().meta if self.data() is not None else None
        origin = (end, self._tracks, (meta.source, meta.session) if meta else None)
        if self._origin != origin or self._position() is None:
            self._preview = None
        self._origin = origin
        self._controls()

    def _retranslate(self):
        self._controls()
        super()._retranslate()

    def _controls(self):
        if not self._buttons:
            return
        rate = self._value("rate", trusted=True)
        paused = self._value("paused", trusted=True)
        valid = self._position() is not None and paused is not None and rate is not None and rate > 0
        gap = T("layout.inline.gap")
        w = min(116, (self.width()-5*gap)//4)
        compact = w < 100
        for i, (button, key) in enumerate(zip(self._buttons, (
                "prev_frame", "play_track" if paused is not False else "pause_track",
                "next_frame", "change_rate"))):
            text = self._text(key)
            shown = text if not compact or i in (1, 3) else ("‹" if i == 0 else "›")
            if i == 3:
                shown = f"{rate:g}×" if rate is not None and rate > 0 else self._text("blank")
            button.setText(shown)
            button.setToolTip(text)
            button.setAccessibleName(text + (" "+shown if i == 3 else ""))
            button.setEnabled(valid)
            button.setGeometry(gap+i*(w+gap), self.height()-button.height()-gap, w, button.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._controls()

    def _button(self):
        self._intent(("previous", "toggle", "next", "rate")[self._buttons.index(self.sender())])

    def _intent(self, action, target=None):
        self._preview = None
        if not self._buttons[0].isEnabled():
            self.update()
            return
        if action == "toggle":
            action = "play" if self._value("paused") else "pause"
        if action == "rate":
            rates = self._config["rates"]
            rate = self._value("rate")
            target = rates[(rates.index(rate)+1) % len(rates)] if rate in rates else rates[0]
        self.update()
        self.playback_requested.emit(action, self._position() if target is None else target)

    def preview_position(self) -> float | None:
        """拖动时返回预览秒数。松开或取消后返回 None，确认位置始终从数据读取。"""
        return self._preview

    def _track_rect(self):
        pad = 16 if self.width() < 440 else min(126, self.width()*.18)
        return QRectF(pad, 82, self.width()-pad-32, max(30, self.height()-138))

    def _update_data(self):
        # 回放大多只移动游标。沿用基类的旧、新脏区合并，主题、轨道和断点变化时重画。
        end = self._span()
        current = self._preview if self._preview is not None else self._position()
        if not end or not self._tracks or current is None:
            self._update_marks(None)
            return
        rect = self._track_rect()
        x = rect.left()+current/end*rect.width()
        band = QRectF(x-6, 71, 12, rect.bottom()-64)
        # 同一事件循环内连续发布由 Qt 合并；时间文本没有变化时只需擦除旧游标。
        clock = self._time(current, end < 60)
        regions = [band]
        if clock != getattr(self, "_previous_clock", None):
            regions.append(QRectF(0, 0, self.width(), 37))
        self._previous_clock = clock
        gaps = tuple(tuple(self._breaks[key]) for key in self._tracks)
        self._update_marks((end, self._tracks, gaps, self._markers, self._preview is not None), *regions)

    def _preview_at(self, x):
        rect = self._track_rect()
        target = min(1., max(0., (x-rect.left())/rect.width())) * self._span()
        if self._markers and self._config["snap_to_events"]:
            nearest = min(self._markers, key=lambda t: abs(t-target))
            if abs(nearest-target)/self._span()*rect.width() <= 8:
                target = nearest
        self._preview = target
        self.update()

    def mousePressEvent(self, event):
        if (not self._details and event.button() == Qt.LeftButton and self._buttons[0].isEnabled()
                and self._track_rect().adjusted(-8, -24, 8, 8).contains(event.position())):
            self._preview_at(event.position().x())
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._preview is not None:
            self._preview_at(event.position().x())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._preview is not None and event.button() == Qt.LeftButton:
            self._preview_at(event.position().x())
            self._intent("seek", self._preview)
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape and self._preview is not None:
            self._preview = None
            self.update()
        elif key in (Qt.Key_Left, Qt.Key_Right):
            self._intent("previous" if key == Qt.Key_Left else "next")
        elif key == Qt.Key_Space:
            if not event.isAutoRepeat():
                self._intent("toggle")
        elif key in (Qt.Key_Home, Qt.Key_End):
            self._intent("seek", 0. if key == Qt.Key_Home else self._span())
        else:
            super().keyPressEvent(event)
            for button in self._buttons:
                button.setHidden(self._details)

    def focusOutEvent(self, event):
        self._preview = None
        super().focusOutEvent(event)
        for button in self._buttons:
            button.setHidden(False)

    def _suspend(self):
        self._preview = None
        super()._suspend()

    def _summary(self):
        return " · ".join(filter(None, (super()._summary(), ", ".join(self._tracks),
                         *(f"{key} {start:g}–{stop:g} "+self._text("unit.s")
                           for key in self._tracks for start, stop in self._breaks[key][:4]))))

    @staticmethod
    def _time(seconds, fine=False):
        value = round(seconds*100)
        mins, rest = divmod(value, 6000)
        return f"{mins:02d}:{rest//100:02d}"+(f".{rest%100:02d}" if fine else "")

    def _draw_visible(self, p, area, region):
        self._draw(p, area, region)

    def _draw(self, p, area, region=None):
        box = area.adjusted(12, 0, -12, -46)
        end = self._span()
        if not end or not self._tracks:
            state = self.quality("duration" if not end else "tracks")
            label(p, box, self._text(state if state != "valid" else "invalid"), "text.secondary")
            return
        rect = self._track_rect()
        def x(time):
            return rect.left()+time/end*rect.width()
        current = self._preview if self._preview is not None else self._position()
        narrow = self.width() < 440
        merged = narrow or len(self._tracks)*24 > rect.height()
        top = QRectF(box.left(), 0, box.width(), 36)
        names = " / ".join(self._tracks)
        caption = self._text("replay_preview") if self._preview is not None else (
            names if merged else self._title_text())
        label(p, top.adjusted(0, 0, -148, 0), caption, weight="semibold", align=Qt.AlignLeft)
        time = self._time(current, end < 60) if current is not None else self._text("blank")
        label(p, top, time+" / "+self._time(end), "instrument.actual", "title.sm", align=Qt.AlignRight)
        n = max(1, int(rect.width()/80))
        for i in range(n+1):
            t = i/n*end
            px = x(t)
            box_time = QRectF(max(1, min(self.width()-66, px-33)), 36, 66, 22)
            if region is None or region.intersects(box_time.adjusted(-4, -4, 4, 4).toAlignedRect()):
                label(p, box_time, self._time(t, end < n), "text.secondary", "sm")
            line_box = QRectF(px-3, 57, 6, rect.bottom()-54)
            if region is None or region.intersects(line_box.toAlignedRect()):
                p.setPen(pen("border.strong", dashed=True))
                p.drawLine(QPointF(px, 60), QPointF(px, rect.bottom()))
        for t in self._markers:
            marker(p, QPointF(x(t), 74), 0, 0, 5, role="instrument.draft")
        rows = [self._tracks] if merged else [(t,) for t in self._tracks]
        step = rect.height()/len(rows)
        for i, names in enumerate(rows):
            y = rect.y()+(i+.5)*step
            if not merged:
                label(p, QRectF(box.left(), y-step/2, rect.left()-box.left()-10, step),
                      names[0], align=Qt.AlignLeft, weight="medium")
            h = min(step*.64, 24)
            strip = QRectF(rect.left(), y-h/2, rect.width(), h)
            p.fillRect(strip, ink("bg.muted"))
            role = ("instrument.actual", "primary", "instrument.selected")[i % 3]
            p.fillRect(strip.adjusted(0, h*.28, 0, -h*.28), ink(role))
            if self._config["show_gaps"]:
                for key in names:
                    for start, stop in self._breaks[key]:
                        gap = QRectF(x(start), strip.top(), x(stop)-x(start), h)
                        p.fillRect(gap, ink("bg.muted"))
                        with clipped(p, gap):
                            p.setPen(pen("text.secondary", 1.5))
                            for j in range(-10, int(gap.width())+8, 7):
                                p.drawLine(gap.bottomLeft()+QPointF(j, 0), gap.topLeft()+QPointF(j+10, 0))
        if current is not None:
            role = "instrument.draft" if self._preview is not None else "text.primary"
            p.setPen(pen(role, 2, dashed=self._preview is not None))
            p.drawLine(QPointF(x(current), 76), QPointF(x(current), rect.bottom()))
            p.setBrush(ink(role))
            p.drawEllipse(QPointF(x(current), rect.bottom()), 3, 3)
        if self._config["show_gaps"] and self.width() > 580:
            label(p, QRectF(self.width()-110, self.height()-44, 96, 40),
                  "///   "+self._text("replay_gaps"), "text.secondary", align=Qt.AlignRight)


class InstrumentClock(DataInstrument):
    """指针和数字时钟使用同一外部时刻。经过与剩余按持续时长显示，不随跨日归零。"""

    timer_requested = Signal(str, arguments=["action"])
    _title = "C05"
    _fields = {"utc": "datetime", "zone": "str", "elapsed": "s", "remaining": "s?", "state": "str", "clock": "str"}
    _defaults = {"show_seconds": True, "use_24h": True}
    _preferred, _minimum = (616, 280), (246, 210)

    def __init__(self, parent=None, *, clock=None):
        self._focus_timer = "elapsed"
        super().__init__(parent, clock=clock)

    def _stamp(self, local=False):
        utc = self._value("utc", trusted=True)
        if utc is not None:
            try:
                name = self._value("zone", trusted=True) if local else "UTC"
                if name:
                    return utc.astimezone(_zone(name))
            except (ValueError, OverflowError, OSError):
                pass

    def _zone_label(self):
        here, utc = self._stamp(True), self._stamp()
        if not here or not utc:
            return self._text("unknown")
        days = (here.date()-utc.date()).days
        suffix = f" ({days:+d})" if days else ""
        return self._value("zone")+suffix

    def _format(self, field):
        value = self._value(field, trusted=True)
        if value is None:
            return self._text(self.quality(field))
        sec = self._config["show_seconds"]
        if field in ("utc", "zone"):
            stamp = self._stamp(field == "zone")
            if stamp is None:
                return self._text("invalid")
            hour = stamp.hour
            prefix = ""
            if not self._config["use_24h"]:
                prefix = self._text("clock_pm" if hour >= 12 else "clock_am")+" "
                hour = hour%12 or 12
            return prefix+f"{hour:02}:{stamp.minute:02}"+(f":{stamp.second:02}" if sec else "")
        if field in ("elapsed", "remaining"):
            if value < 0:
                return self._text("invalid")
            hours, rest = divmod(int(value), 3600)
            minutes, seconds = divmod(rest, 60)
            return f"{hours:02}:{minutes:02}"+(f":{seconds:02}" if sec else "")
        if value in ("sim", "wall", "running", "paused"):
            return self._text("watch_"+value)
        return value

    def _summary(self):
        utc = self._stamp()
        return " · ".join((utc.date().isoformat() if utc else self._text("unknown"),
                           self._zone_label(), self._name(self._focus_timer), super()._summary()))

    def _rows(self):
        gap = T("layout.inline.gap")
        face = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        if self.width() >= 500:
            face.setLeft(self.width()*.45)
        step = face.height()/5
        return {key: QRectF(face.left(), face.top()+step*i, face.width(), step)
                for i,key in enumerate(("clock", "utc", "zone", "elapsed", "remaining"))}

    def _switch(self, field):
        self._focus_timer = field
        self._accessible()
        self.update()

    def keyPressEvent(self, event):
        if not self._details and event.key() == Qt.Key_Space:
            state = self._value("state", trusted=True)
            if state in ("running", "paused") and not event.isAutoRepeat():
                self.timer_requested.emit("pause" if state == "running" else "resume")
            return
        if not self._details and event.key() in (Qt.Key_Up, Qt.Key_Down):
            self._switch("remaining" if self._focus_timer == "elapsed" else "elapsed")
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton:
            for key, box in self._rows().items():
                if key in ("elapsed", "remaining") and box.contains(event.position()):
                    self._switch(key)
                    return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        stamp = self._stamp()
        rows = self._rows()
        if area.width() >= 500:
            face = area.adjusted(10, 10, rows["clock"].left()-area.width()-10, -34)
            center = face.center()
            r = min(face.width(), face.height())/2-2
            p.setPen(pen("border.strong", 1.5))
            p.setBrush(ink("bg.muted"))
            p.drawEllipse(disc(center, r))
            ticks(p, center, r-4, 0, 360, 60, length=8)
            for i in range(1, 13):
                label(p, disc(polar(center, r-26, i*30), 12), i, "text.primary", "md", weight="medium")
            if stamp is not None:
                seconds = stamp.second if self._config["show_seconds"] else 0
                minute = stamp.minute+seconds/60
                hands = [((stamp.hour%12+minute/60)*30, .46, 4), (minute*6, .68, 2.5)]
                if self._config["show_seconds"]:
                    hands.append((seconds*6, .85, 1.5))
                for angle, length, width in hands:
                    p.setPen(pen("instrument.actual" if width < 2 else "text.primary", width))
                    p.drawLine(polar(center, -6, angle), polar(center, length*r, angle))
                p.setBrush(ink("instrument.actual"))
                p.drawEllipse(disc(center, 4))
                label(p, QRectF(face.left(), area.bottom()-32, face.width(), 26),
                      stamp.date().isoformat()+"   "+self._text("wx_utc"), "text.secondary", "sm")
        for key, box in rows.items():
            if key == self._focus_timer:
                p.fillRect(box, ink("primary.subtle"))
            name = self._zone_label() if key == "zone" else self._format(key) if key == "clock" else self._name(key)
            value = self._format("state" if key == "clock" else key)
            small = box.width() < 292 or len(value) > 9
            right = min(box.width()*.5, 168)
            label(p, box.adjusted(6, 0, -right, 0), name, "text.secondary",
                  "sm" if small else "md", align=Qt.AlignLeft)
            label(p, box.adjusted(box.width()-right, 0, -6, 0), value,
                  "instrument.actual" if key in ("zone", self._focus_timer) else "text.primary",
                  "md" if small or key=="clock" else "title.md", align=Qt.AlignRight, weight="semibold")


class BatteryMonitor(IndexedSelection, DataInstrument):
    """按编号检查电池组，电流符号服从设备定义。预测只读且随所属测点过期。"""

    pack_selected = Signal(str, arguments=["pack_id"])
    _title = "C06"
    _fields = {"packs": "record[]"}
    _defaults = {"current_positive": "discharge", "show_estimate": True}
    _choices = {"current_positive": ("charge", "discharge")}
    _id_column, _record_key, _selection_signal = "packs", "id", "pack_selected"
    _readings = (("voltage", "v"), ("current", "a"), ("power", "kw"), ("temp", "celsius"))
    _minimum, _preferred = (248, 236), (608, 274)

    def _configured(self, previous):
        self._expanded = False
        self._accessible()

    def _selection_changed(self, key):
        self._expand(False)
        super()._selection_changed(key)

    def _flow(self):
        v, q = self._at(self._selected, "current", "a")
        if q != "valid":
            return self._text(q)
        if not v:
            return self._text("cell_idle")
        out = (v > 0) == (self._config["current_positive"] == "discharge")
        return self._text("cell_discharge" if out else "cell_charging")

    def _charge(self):
        v, q = self._at(self._selected, "charge", "pct")
        return v if q == "valid" and 0 <= v <= 100 else None

    def _remaining(self):
        sec, state = self._at(self._selected, "remaining", "s")
        when, quality = self._at(self._selected, "estimated", "datetime")
        if state != "valid" or sec < 0:
            return self._text(state if state != "valid" else "invalid")
        if quality not in ("valid", "missing"):
            return self._text(quality)
        if self._expanded:
            return when.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if when else self._text("missing")
        return f"{sec/60:.1f} "+self._text("unit.min") if sec >= 60 else f"{sec:g} "+self._text("unit.s")

    def _source(self):
        row = self._value("packs")[self._index[self._selected]]
        source = member(row.get("source"), "str", self._now(), trusted=True)[0]
        return source or self._channels.readings["packs"].source or self.data().meta.source

    def _summary(self):
        k = self._selected
        if k is None:
            return super()._summary()
        values = [self._text("cell_"+field)+" "+self._cell(k, field, unit) for field, unit in self._readings]
        if self._config["show_estimate"]:
            values.append(self._text("cell_stamp" if self._expanded else "cell_time")+" "+self._remaining())
        return " · ".join(filter(None, (k, self._source(), self._flow(), self._cell(k, "charge", "pct"), *values)))

    def _estimate_box(self):
        return QRectF(8, self.height()-52, self.width()-16, 44)

    def mousePressEvent(self, event):
        if self._selected and event.button() == Qt.LeftButton:
            if self._config["show_estimate"] and self._estimate_box().contains(event.position()):
                self._expand(not self._expanded)
                return
            if event.position().y() < 44:
                self._step(-1 if event.position().x() < self.width()/2 else 1)
                return
        super(IndexedSelection, self).mousePressEvent(event)

    def _battery(self, p, box):
        level = self._charge()
        cell = box.adjusted(5, 4, -12, -4)
        p.setPen(pen("text.secondary", 2, dashed=level is None))
        p.setBrush(ink("bg.muted"))
        p.drawRoundedRect(cell, T("radius.sm"), T("radius.sm"))
        tip = QRectF(cell.right(), cell.center().y()-cell.height()*.2, 7, cell.height()*.4)
        p.fillRect(tip, ink("text.secondary"))
        w = (cell.width()-6)/10
        for i in range(10):
            segment = QRectF(cell.left()+4+i*w, cell.top()+4, w-2, cell.height()-8)
            p.fillRect(segment, ink("instrument.grid", .3))
            if level is not None:
                segment.setWidth(segment.width()*min(1., max(0., level/10-i)))
                p.fillRect(segment, ink("instrument.actual"))

    def _draw(self, p, area):
        k = self._selected
        if not k:
            super()._draw(p, area)
            return
        title = QRectF(10, 4, area.width()-20, 36)
        info = "   ".join(filter(None, (k, self._source())))
        label(p, title.adjusted(0, 0, -88, 0), "‹   "+info+"   ›", align=Qt.AlignLeft, weight="medium")
        label(p, title.adjusted(title.width()-88, 0, 0, 0), self._flow(), "instrument.actual", "sm",
              align=Qt.AlignRight, weight="semibold")
        compact = area.width() < 446
        box = area.adjusted(10, 44, -10, -54 if self._config["show_estimate"] else -8)
        charge = self._charge()
        state = self._at(k, "charge", "pct")[1]
        percent = self._cell(k, "charge", "pct") if charge is not None else self._text(
            state if state != "valid" else "out_of_range")
        if compact:
            face = QRectF(box.x(), box.y(), box.width()-80, 34)
            self._battery(p, face)
            label(p, QRectF(face.right(), box.y(), 80, 34), percent, weight="medium")
            box.adjust(0, 38, 0, 0)
        else:
            face = QRectF(box.x(), box.y(), box.width()*.46, box.height())
            self._battery(p, face.adjusted(0, 6, 0, -50))
            label(p, QRectF(face.left(), face.bottom()-48, face.width(), 48),
                  self._text("cell_charge")+"    "+percent, "instrument.actual", "title.sm", weight="semibold")
            box.setLeft(face.right()+10)
        for i, (name, unit) in enumerate(self._readings):
            cell = QRectF(box.x()+(i%2)*box.width()/2, box.y()+(i//2)*box.height()/2, box.width()/2, box.height()/2)
            cell.setHeight(cell.height()*.5)
            label(p, cell, self._text("cell_"+name), "text.secondary", "sm")
            label(p, cell.translated(0, cell.height()), self._cell(k, name, unit), "text.primary",
                  "md" if compact else "title.sm", weight="medium")
        if self._config["show_estimate"]:
            row = self._estimate_box()
            p.fillRect(row, ink("bg.muted"))
            label(p, row, self._text("cell_stamp" if self._expanded else "cell_time")+"   "+self._remaining(),
                  "text.primary", "sm" if compact else "md", weight="medium")


class InstrumentEventLog(RecordRows, DataInstrument):
    """同一时间轴上的源时刻和接收时刻。回放定位按事件编号请求，绝不修改原始次序。"""

    seek_requested = Signal(str, arguments=["event_id"])
    _title = "C07"
    _fields = {"events": "record[]"}
    _defaults = {"order_by": "source_at", "show_delay": True}
    _choices = {"order_by": ("source_at", "received_at")}
    _id_column = "events"
    _head_height, _title_height, _foot_height = 58, 34, 84
    _row_height, _compact_width = 42, 462
    _minimum, _preferred = (276, 248), (672, 340)

    def __init__(self, parent=None, *, clock=None):
        self._extent = None
        self._history_index = 0
        super().__init__(parent, clock=clock)

    def _time(self, k, field):
        value, state = self._at(k, field, "datetime")
        return value.astimezone(timezone.utc) if state == "valid" else None

    def _stamp(self, k, field, full=False):
        dt = self._time(k, field)
        if dt is None:
            return self._text(self._at(k, field, "datetime")[1])
        return dt.strftime("%Y-%m-%d %H:%M:%S.%f" if full else "%H:%M:%S.%f")[:-3]

    def _ordered(self):
        field = self._config["order_by"]
        def order(key):
            stamp = self._time(key, field)
            return stamp is None, stamp
        return tuple(sorted(self._index, key=order))

    def _changed(self, previous):
        super()._changed(previous)
        times = [v for k in self._index for field in ("source_at", "received_at")
                 if (v := self._time(k, field)) is not None]
        self._extent = (min(times), max(times)) if times else None
        self._history_index = 0
        self._accessible()

    def _selection_changed(self, key):
        self._history_index = 0

    def _history(self, key):
        values, state = self._at(key, "history", "str[]")
        if state != "valid":
            return ()
        now = self._now()
        return tuple(v for field in sequence(values) if (v := member(field, "str", now, trusted=True)[0]))

    def find_events(self, query: str) -> tuple[str, ...]:
        """在当前排序中按编号、来源、版本或历史文字查找事件，返回匹配的原编号。"""
        text = query.casefold().strip()
        return tuple(k for k in self._ordered() if any(text in word.casefold() for word in
                     (k, self._row_text(k, "source"), self._cell(k, "revision", "int"), *self._history(k))))

    def _delay(self, key):
        a, b = self._time(key, "source_at"), self._time(key, "received_at")
        if a is None or b is None:
            return self._text("blank")
        return f"{(b-a).total_seconds():+.3f} "+self._text("unit.s")

    def _summary(self):
        k = self._selected
        if k is None:
            return super()._summary()
        return " · ".join((k, self._row_text(k, "source"), self._cell(k, "revision", "int"),
                           self._stamp(k, "source_at", True), self._stamp(k, "received_at", True),
                           self._delay(k), *self._history(k)))

    def _seek(self):
        if self._selected and self._time(self._selected, "source_at") is not None:
            self.seek_requested.emit(self._selected)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Enter, Qt.Key_Return):
            if not event.isAutoRepeat():
                self._seek()
        elif key in (Qt.Key_PageUp, Qt.Key_PageDown):
            history = self._history(self._selected)
            if history:
                self._history_index = (self._history_index+(1 if key == Qt.Key_PageDown else -1))%len(history)
                self.update()
        else:
            super().keyPressEvent(event)

    def _button(self):
        return QRectF(self.width()-112, self.height()-44, 104, 36)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._button().contains(event.position()):
            self._seek()
            return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        super()._draw(p, area)
        row = QRectF(8, 33, area.width()-16, 23)
        for i, key in enumerate(("event_time", "event_arrival")):
            x = row.x()+row.width()*i/2
            point = QPointF(x+8, row.center().y())
            p.setPen(Qt.NoPen)
            p.setBrush(ink("instrument.actual" if not i else "text.primary"))
            if i:
                p.drawRect(disc(point, 4))
            else:
                p.drawEllipse(disc(point, 4))
            title = self._text(key)+"  "+self._text("wx_utc")
            label(p, QRectF(x+18, row.y(), row.width()/2-18, row.height()), title,
                  "text.secondary", "sm", align=Qt.AlignLeft)

    def _draw_row(self, p, row, key, selected):
        x, y, w, h = row.getRect()
        compact = w < self._compact_width
        name = key+"  ·  "+self._row_text(key, "source")
        label(p, QRectF(x, y, w if compact else 152, h/2 if compact else h),
              name, "text.primary", "sm", align=Qt.AlignLeft, weight="medium")
        if compact:
            for i, field in enumerate(("source_at", "received_at")):
                label(p, QRectF(x+i*w/2, y+h/2, w/2, h/2), self._stamp(key, field),
                      "instrument.actual" if not i else "text.primary", "sm", align=Qt.AlignLeft)
            return
        if self._config["show_delay"]:
            label(p, QRectF(x+w-90, y, 90, h), self._delay(key), "text.secondary", "sm", align=Qt.AlignRight)
        if not self._extent:
            return
        lo, hi = self._extent
        span = (hi-lo).total_seconds()
        points = []
        length = w-176-(92 if self._config["show_delay"] else 0)
        for field in ("source_at", "received_at"):
            stamp = self._time(key, field)
            if stamp is not None:
                frac = (stamp-lo).total_seconds()/span if span else .5
                points.append(QPointF(x+164+length*frac, y+h/2))
            else:
                points.append(None)
        a, b = points
        if a is not None and b is not None:
            p.setPen(pen("instrument.draft" if selected else "text.secondary", 2))
            p.drawLine(a, b)
        p.setPen(Qt.NoPen)
        if b is not None:
            p.setBrush(ink("text.primary"))
            p.drawRect(disc(b, 5))
        if a is not None:
            p.setBrush(ink("instrument.actual"))
            p.drawEllipse(disc(a, 4))

    def _draw_footer(self, p, box):
        k = self._selected
        times = "    ".join(self._stamp(k, field) for field in ("source_at", "received_at"))
        line = QRectF(box.x(), box.y(), box.width(), 24)
        label(p, line, k+"    "+times, "text.primary", "sm", weight="medium", align=Qt.AlignLeft)
        revision = self._text("event_revision")+" "+self._cell(k, "revision", "int")
        when = self._time(k, "source_at")
        title = revision+("  ·  "+when.date().isoformat() if when else "")
        if self._config["show_delay"] and self.width() >= 418:
            title += "    "+self._text("event_delay")+" "+self._delay(k)
        label(p, line.translated(0, 22), title, "text.secondary", "sm", align=Qt.AlignLeft)
        history = self._history(k)
        if history:
            i = self._history_index % len(history)
            note = (f"{i+1} / {len(history)}   " if len(history)>1 else "")+history[i]
            label(p, line.translated(0, 48).adjusted(0, 0, -112, 0), note,
                  "text.secondary", "sm", align=Qt.AlignLeft)
        button = self._button()
        p.setBrush(ink("primary.subtle"))
        p.setPen(pen("focus"))
        p.drawRoundedRect(button, T("radius.sm"), T("radius.sm"))
        label(p, button, self._text("event_seek"), "text.primary", "sm", weight="medium")


class ReferenceBadge(DataLayer):
    """跟随读数的只读标记。校验显示单位、基准和来源，不修改或换算数据。"""

    _hosts = ("A03", "M05")
    _title = "C08"
    _fields = {"unit": "str", "reference": "str", "source": "str", "label": "str"}
    _defaults = {"compact": False, "show_source": True, "anchor": "value_end"}
    _choices = {"anchor": ("value_end", "below")}

    def _status(self):
        host = self._host()
        if host is None:
            return "missing"
        pressure = host._title == "A03"
        field, basis = ("altitude", "pressure_mode") if pressure else ("depth", "reference")
        unit = "ft" if pressure else host.config()["unit"]
        for obj, key in ((host, field), (host, basis), (self, "unit"), (self, "reference")):
            if obj.quality(key) != "valid":
                return obj.quality(key)
        reading = host._channels.readings[field]
        if self._value("unit") != unit:
            return "badge_unit"
        reference = self._value("reference")
        if (reference != host._value(basis, trusted=True)
                or (reading.reference and reference != reading.reference)):
            return "ref_mismatch"
        if reading.source and self._value("source") and self._value("source") != reading.source:
            return "badge_source"
        return "valid"

    def _detail(self):
        parts = [self._value("label")]
        if self._config["show_source"]:
            parts.append(self._value("source") or self._text(self.quality("source")))
        return " · ".join(filter(None, parts))

    def _summary(self):
        status = self._status()
        if status != "valid":
            return self._text("C08") + " · " + self._text(status)
        return " · ".join(filter(None, (self._value("unit"), self._value("reference"), self._detail())))

    def _reserved(self):
        host = self._host()
        expanded = host.hasFocus() or (not self._config["compact"] and host.width() >= 350)
        return 56 if expanded and host.height() >= 160 else 32

    def _paint(self, p):
        host = self._host()
        h = self._reserved()
        box = QRectF(8, host.height()-h, host.width()-16, h-4)
        status = self._status()
        if status != "valid":
            p.fillRect(box, ink("warning.subtle"))
            label(p, box, self._text(status), weight="medium")
            return
        end = self._config["anchor"] == "value_end" and host.width() >= 420
        width = min(188, box.width())
        x = box.right()-width if end else box.center().x()-width/2
        unit = QRectF(x, box.y(), width*.34, 26)
        ref = QRectF(unit.right()+4, box.y(), width*.66-4, 26)
        p.setPen(Qt.NoPen)
        for rect, role in ((unit, "bg.muted"), (ref, "primary.subtle")):
            p.setBrush(ink(role))
            p.drawRoundedRect(rect, T("radius.sm"), T("radius.sm"))
        label(p, unit, self._text("unit."+self._value("unit")), weight="semibold")
        label(p, ref, self._value("reference"), "instrument.actual", weight="semibold")
        if h == 56:
            label(p, box.adjusted(0, 26, 0, 0), self._detail(), "text.secondary", "sm",
                  align=Qt.AlignRight if end else Qt.AlignCenter)
        elif end and host.hasFocus():
            label(p, QRectF(box.left(), box.top(), max(0, x-box.left()-8), 26),
                  self._detail(), "text.secondary", "sm", align=Qt.AlignLeft)


class ChannelComparison(DataLayer):
    """多通道比较变体。只将状态有效且单位一致的读数放上公共刻度。"""

    channel_selected = Signal(str, arguments=["device_id"])
    _hosts = ("A10", "M11")
    _title = "C10"
    _fields = {"metric": "str", "unit": "str", "channels": "record[]"}
    _defaults = {"scale_min": 0, "scale_max": 100, "layout": "bars"}
    _choices = {"layout": ("bars", "table")}

    def __init__(self):
        self._rows = {}
        self._selected = None
        super().__init__()

    def _validate_config(self, options):
        low, high = options["scale_min"], options["scale_max"]
        if not (finite(low) and finite(high) and low < high):
            raise ValueError("通道比较需要有限递增的量程")

    def _changed(self):
        rows = {}
        repeated = set()
        for row in sequence(self._value("channels")):
            if not isinstance(row, Mapping):
                continue
            key = member(row.get("id"), "str", self._now(), trusted=True)[0]
            if key:
                if key in rows:
                    repeated.add(key)
                rows[key] = row
        self._rows = {k: v for k, v in rows.items() if k not in repeated}
        if self._selected not in self._rows:
            self._selected = next(iter(self._rows), None)

    def selected_id(self) -> str | None:
        """取得正在比较的通道编号。"""
        return self._selected

    def set_selected_id(self, key: str) -> None:
        """按当前帧的独立设备编号选中通道。"""
        self._check_thread()
        if key not in self._rows:
            raise KeyError(key)
        if self._selected != key:
            self._selected = key
            self._update()
            self.channel_selected.emit(key)

    def _reading(self, key):
        row = self._rows[key]
        now = self._now()
        sample = row.get("value")
        value, quality = member(sample, "float", now, trusted=True)
        state, status = member(row.get("state"), "str", now, trusted=True)
        if state != "valid":
            if state in ("missing", "stale", "invalid", "suspect"):
                return None, self._text(state)
            return None, state or self._text(status if status != "valid" else "invalid")
        if value is None:
            return None, self._text(quality)
        unit = self._value("unit")
        if not unit or not self._value("metric"):
            return None, self._text("missing")
        row_unit = member(row.get("unit", unit), "str", now, trusted=True)[0]
        actual = sample.unit if isinstance(sample, Reading) and sample.unit else row_unit
        if row_unit != unit or actual != unit:
            if actual and (actual == row_unit or row_unit == unit):
                return None, f"{value:g} {actual} · " + self._text("comparison_other")
            return None, self._text("invalid")
        low, high = self._config["scale_min"], self._config["scale_max"]
        flag = "↑ " if value > high else "↓ " if value < low else ""
        return value, f"{flag}{value:g} {unit}"

    def _range_text(self):
        return (f"{self._config['scale_min']:g} – {self._config['scale_max']:g} "
                + (self._value("unit") or self._text("missing")))

    def _summary(self):
        parts = [self._value("metric") or self._text("C10"), self._range_text()]
        if self._selected is not None:
            parts.extend([self._selected, self._reading(self._selected)[1]])
        return " · ".join(parts)

    def _bars(self):
        return self._config["layout"] == "bars" and self._host().width() >= 390

    def _boxes(self):
        host = self._host()
        head = 62 if self._bars() else 38
        area = QRectF(host.rect()).adjusted(10, head, -10, -8)
        keys = tuple(self._rows)
        if not keys:
            return {}
        count = min(len(keys), max(1, int(area.height()/host._hit_size())))
        start = max(0, min(len(keys)-count, keys.index(self._selected)-count//2))
        step = min(64, area.height()/count)
        return {key: QRectF(area.x(), area.y()+i*step, area.width(), step)
                for i, key in enumerate(keys[start:start+count])}

    def _input(self, event):
        if self._selected is None:
            return False
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            keys = tuple(self._rows)
            i = keys.index(self._selected) + (1 if event.key() == Qt.Key_Down else -1)
            self.set_selected_id(keys[i % len(keys)])
            return True
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            for key, box in self._boxes().items():
                if box.contains(event.position()):
                    self.set_selected_id(key)
                    return True
        return False

    def _paint(self, p):
        area = QRectF(self._host().rect()).adjusted(10, 4, -10, -8)
        title = QRectF(area.x(), area.y(), area.width()*.54, 32)
        label(p, title, self._value("metric") or self._text("C10"),
              "text.primary", "title.sm", align=Qt.AlignLeft, weight="semibold")
        label(p, QRectF(title.right(), title.top(), area.width()*.46, 32),
              self._range_text(), "text.secondary", "sm", align=Qt.AlignRight)
        boxes = self._boxes()
        if not boxes:
            state = self.quality("channels")
            label(p, area, self._text("empty" if state == "valid" else state))
            return
        low, high = self._config["scale_min"], self._config["scale_max"]
        bars = self._bars()
        left = area.left()+min(116, area.width()*.25)
        right = area.right()-min(124, area.width()*.28)
        if bars:
            bottom = next(reversed(boxes.values())).bottom()
            for i in range(6):
                x = left+(right-left)*i/5
                label(p, QRectF(x-(right-left)/10, 32, (right-left)/5, 24),
                      f"{low+(high-low)*i/5:g}", "text.secondary", "sm")
                p.setPen(pen("instrument.grid", 1, True))
                p.drawLine(QPointF(x, 58), QPointF(x, bottom))
        for key, box in boxes.items():
            selected = key == self._selected
            if selected:
                p.fillRect(box.adjusted(0, 2, 0, -2), ink("primary.subtle"))
                p.fillRect(QRectF(box.x(), box.y()+4, 3, box.height()-8), ink("focus"))
            role = "instrument.actual" if selected else "text.primary"
            value, text = self._reading(key)
            name = QRectF(box.x()+8, box.y(), left-box.x()-14 if bars else box.width()*.42-10, box.height())
            label(p, name, key, role, align=Qt.AlignLeft, weight="semibold")
            start = name.right()+4
            if bars and value is not None:
                rail = QRectF(left, box.center().y()-6, right-left, 12)
                p.fillRect(rail, ink("bg.muted"))
                def position(v):
                    return left+(right-left)*max(0, min(1, (v-low)/(high-low)))
                a, b = position(0), position(value)
                p.fillRect(QRectF(min(a, b), rail.top(), abs(a-b), rail.height()),
                           ink("instrument.actual" if selected else "primary"))
                p.setPen(pen(role, 2))
                p.drawLine(QPointF(b, rail.top()-2), QPointF(b, rail.bottom()+2))
                start = right+4
            label(p, QRectF(start, box.y(), box.right()-start-4, box.height()),
                  text, role if value is not None else "text.secondary", align=Qt.AlignRight,
                  weight="medium")
