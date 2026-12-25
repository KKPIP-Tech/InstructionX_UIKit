# -*- coding: utf-8 -*-
"""独立显示呼叫、通话和来源质量。所有动作只向宿主报告请求。"""

from collections.abc import Mapping

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QSizePolicy

from ._render.controls import box
from ._render.view import ink, label, pen
from ._status_widget import StatusWidget
from ._wave_scene import line
from .source import MedicalError
from ..components import Button
from ..icons import get_pixmap, icon_names
from ..theme import T


def _descriptor(data, keys):
    if not isinstance(data, Mapping) or set(data)-keys:
        raise MedicalError("call.fields")
    if not isinstance(data.get("text"), str) or not data["text"] or len(data["text"]) > 256:
        raise MedicalError("call.label")


class CallTile(StatusWidget):
    """可嵌入的原生远呼单元。动作、文字、类别和两条状态均由宿主给出。"""

    action_requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._slots = []
        self._observed = {}
        self._meta = ()
        self._icons = {}
        self._sync()

    @staticmethod
    def _validate(values):
        if not isinstance(values, Mapping) or set(values)-{
                "location", "category", "wait", "icon", "call", "talk", "actions", "stamp"}:
            raise MedicalError("call.fields")
        for key in ("location", "category", "wait", "stamp", "icon"):
            value = values.get(key, "")
            if not isinstance(value, str) or len(value) > 256 or key == "location" and not value:
                raise MedicalError("call.location")
        if values.get("icon") and values["icon"] not in icon_names():
            raise MedicalError("call.icon")
        for key in ("call", "talk"):
            data = values.get(key)
            _descriptor(data, {"text", "tone", "active"})
            if data.get("tone", "muted") not in ("muted", "warning", "success", "danger", "primary"):
                raise MedicalError("call.tone")
            if type(data.get("active", False)) is not bool:
                raise MedicalError("call.active")
        actions = values.get("actions", ())
        if not isinstance(actions, tuple) or len(actions) > 4:
            raise MedicalError("call.actions")
        seen = set()
        for entry in actions:
            _descriptor(entry, {"text", "key", "variant", "enabled", "offline"})
            key = entry.get("key")
            if not isinstance(key, str) or not key or key in seen:
                raise MedicalError("call.key")
            if (entry.get("variant", "default") not in ("default", "primary", "danger", "text") or
                    not all(type(entry.get(k, False)) is bool for k in ("enabled", "offline"))):
                raise MedicalError("call.action")
            seen.add(key)

    def _sync(self):
        self._icons.clear()
        current = self._feed.current
        self._observed.clear()
        self._meta = current.values.get("actions", ()) if current else ()
        while len(self._slots) < len(self._meta):
            button = Button(parent=self, block=True)
            button.pressed.connect(self._observe)
            button.clicked.connect(self._clicked)
            self._slots.append(button)
        for index, button in enumerate(self._slots):
            button.setDown(False)
            button.setToolTip("")
            if index >= len(self._meta):
                button.setText("")
                button.setAccessibleName("")
                button.setEnabled(False)
                button.hide()
            else:
                spec = self._meta[index]
                button.setText(spec["text"])
                button.setAccessibleName(spec["text"])
                variant = spec.get("variant", "default")
                if variant != button.variant():
                    button.set_variant(variant)
                button.setEnabled(self._enabled(spec))
                button.show()
        self.setAccessibleName(self._text("callTitle"))
        labels = self.displayed_state()
        self.setAccessibleDescription("\n".join(labels.values()) if labels else self._text("callNone"))
        self._arrange()
        self.updateGeometry()
        self.update()

    def _enabled(self, desc):
        live = self._feed.state == "valid"
        return (not self._readonly and desc.get("enabled", True)
                and (live or desc.get("offline", False)))

    def _observe(self):
        button = self.sender()
        index = self._slots.index(button)
        if index < len(self._meta):
            self._observed[button] = self._feed.serial, self._meta[index]["key"]

    def _clicked(self):
        entry = self._observed.pop(self.sender(), None)
        if entry and entry[0] == self._feed.serial:
            self.request(entry[1])

    def request(self, key):
        """请求动作，附观测到的来源、对象和修订。不回写呼叫或通话状态。"""
        observed = self._feed.serial
        self._feed.ready()
        if observed != self._feed.serial:
            return False
        item = next((a for a in self._meta if a["key"] == key), None)
        if not item or not self._enabled(item) or not self.isEnabled():
            return False
        self.action_requested.emit(dict(key=key, ref=self._feed.current.ref, state=self._feed.state))
        return True

    def action_button(self, key):
        """按动作键取得原生按钮，用于配置图标与辅助说明。按钮随快照重新绑定。"""
        return next((self._slots[i] for i, a in enumerate(self._meta) if a["key"] == key), None)

    def displayed_state(self):
        """分别返回位置、类别、等待、来源状态、呼叫与通话，不从事件外推时长。"""
        if not self._feed.current:
            return {}
        data = self._feed.current.values
        return dict(location=data["location"], category=data.get("category", ""), quality=self._status(),
                    wait=data.get("wait", ""), call=data["call"]["text"], talk=data["talk"]["text"],
                    stamp=data.get("stamp", ""))

    def _rows(self):
        return 2 if len(self._meta) > 2 else int(bool(self._meta))

    def _arrange(self):
        count = len(self._meta)
        n = min(count, 2)
        if not n:
            return
        pad, gap = T("layout.gutter"), T("layout.inline.gap")
        w = (self.width()-pad*2-gap*(n-1))//n
        for i in range(count):
            button = self._slots[i]
            h = button.sizeHint().height()
            height = max(28, h)
            y = self.height()-pad-height-(self._rows()-i//n-1)*(height+gap)
            button.setGeometry(pad+i%n*(w+gap), y, w, height)

    def resizeEvent(self, event):
        self._arrange()
        super().resizeEvent(event)

    def sizeHint(self):
        return QSize(406, 186+36*self._rows())

    def minimumSizeHint(self):
        return QSize(242, 176+36*self._rows())

    def _icon(self, p, name, x, y, size, role):
        key = (name, size, role)
        if key not in self._icons:
            self._icons[key] = get_pixmap(name, size, T("color."+role))
        p.drawPixmap(int(x), int(y), self._icons[key])

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            self._draw(p)
        finally:
            p.end()

    def _draw(self, p):
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        box(p, rect, "bg.base", "border", 10)
        text = self._text
        if not self._feed.current:
            label(p, rect, text("callNone"), "medical.muted")
            return
        data = self._feed.current.values
        state = self.displayed_state()
        live = self._feed.state == "valid"
        pad, gap = T("layout.gutter"), T("layout.inline.gap")
        w = self.width()-2*pad
        side = min(w*.35, 122)
        big = self.width() > 346
        left = Qt.AlignLeft | Qt.AlignVCenter
        right = Qt.AlignRight | Qt.AlignVCenter
        dim = "medical.muted"
        fg = "medical.ink" if live else dim
        x = pad
        y = pad+2.
        if big:
            box(p, QRectF(x, y, 46, 46), "primary.subtle", radius=8)
            self._icon(p, data.get("icon") or "bell", x+10, y+10, 26, "primary")
            x += 46+gap
        span = w+pad-x-side-4
        label(p, QRectF(x, y, span, 25), state["location"], fg, "lg" if big else "md",
              align=left, weight="bold")
        label(p, QRectF(x, y+26, span, 22), state["category"], dim, "sm", align=left)
        target = QRectF(w+pad-side, y, side, 20)
        label(p, target, text("callWaiting" if live else "callLastWait"), dim, "sm", align=right)
        label(p, target.translated(0., 24.), state["wait"], fg, "title.md" if big else "lg",
              align=right, weight="bold")
        y += 58.
        p.setPen(pen("border"))
        line(p, pad, y, pad+w, y)
        last = (self._slots[0].y()-9 if self._meta else self.height()-pad)
        middle = min(104., max(64., last-y-27))
        line(p, self.width()*.5, y+10, self.width()*.5, y+middle-6)
        for i, key in enumerate(("call", "talk")):
            x = pad+i*(w*.5+gap)
            column = w*.5-gap
            self._icon(p, ("bell", "phone")[i], x, y+10, 15, dim)
            name = (("callState", "callTalk") if live else ("callLast", "talkLast"))[i]
            label(p, QRectF(x+20, y+5, column-20, 24), text(name), dim, "sm", align=left)
            tone = data[key].get("tone", "muted") if live else "muted"
            role, bg = (dim, "bg.muted") if tone == "muted" else (tone+".hover", tone+".subtle")
            active = data[key].get("active") and live
            available = column-32 if active and column >= 125 else column
            length = label(p, QRectF(), state[key], role, "md", weight="medium")
            width = min(available, max(80., length+30))
            badge = QRectF(x, y+middle*.5, width, 28)
            box(p, badge, bg)
            label(p, badge.adjusted(3, 0, -3, 0), state[key], role, "md", weight="medium")
            if active and column-width >= 30:
                self._icon(p, "sound-high", x+width+6, badge.top()+4, 20, role)
        y += middle+1
        hint = state["quality"] or state["stamp"]
        if hint:
            label(p, QRectF(pad, y, w, 23), hint, "warning.hover" if not live else dim, "sm", align=left)
        if self._meta:
            p.setPen(pen("border"))
            line(p, pad, last, pad+w, last)
