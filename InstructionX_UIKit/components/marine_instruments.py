# -*- coding: utf-8 -*-
"""航行仪表。输入由船载设备的外部适配器或其他宿主提供。"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from .._instruments.base import DataInstrument
from .._instruments.compass import Compass
from .._instruments.drawing import arc, delta, ink, label, marker, pen, polar, ticks
from .._instruments.readouts import readout
from ..theme import T


class MarineHeading(Compass):
    """船首向和对地航迹。点击读数或使用方向键查看来源，保留当前传感器。"""

    source_inspected = Signal(str, arguments=["field"])
    _title = "M01"
    _fields = {"heading": "deg", "course_over_ground": "deg?", "heading_ref": "str", "course_ref": "str"}
    _marine = True
    _references = ("heading_ref", "course_ref")
    _second = "course_over_ground"
    _defaults = {"show_gap": True, "card_up": "heading"}
    _choices = {"card_up": ("heading", "north")}

    def _body(self, p, center, radius, partial):
        if partial:
            return
        p.save()
        p.translate(center)
        p.rotate(self._display - self._origin())
        p.setPen(pen("text.primary", 1.5, True))
        p.drawLine(QPointF(0, -radius * .69), QPointF(0, radius * .62))
        p.setPen(pen("text.primary", 2))
        p.setBrush(ink("bg.base"))
        r = radius
        p.drawPolygon(QPolygonF([QPointF(x*r, y*r) for x, y in (
            (0, -.29), (.07, -.17), (.07, .24), (-.07, .24), (-.07, -.17)
        )]))
        p.drawLine(QPointF(0, -.15*r), QPointF(0, .08*r))
        p.restore()

    def _other(self, p, center, radius, angle):
        p.setPen(pen("instrument.actual", max(2, radius * .02)))
        p.drawLine(polar(center, radius * .32, angle), polar(center, radius * .9, angle))
        marker(p, center, angle + 180, -radius * .94, min(6, radius * .04))
        gap = delta(angle, self._display - self._origin())
        if self._config["show_gap"] and abs(gap) > .2:
            arc(p, center, radius * .5, self._display - self._origin(), gap, "instrument.actual", 2)

    def _extra(self):
        if self._inspect:
            reading = self._channels.readings[self._inspect]
            return self._text("source"), reading.source or self._text("blank")
        if not self._config["show_gap"]:
            return "", ""
        return super()._extra()

    def _select(self, field):
        self._inspect = field
        self.update()
        self.source_inspected.emit(field)

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Left, Qt.Key_Right):
            self._select("heading" if event.key() == Qt.Key_Left else self._second)
        elif event.key() == Qt.Key_Escape and self._inspect is not None and not self._details:
            self._inspect = None
            self.update()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton:
            for field, cell in zip(("heading", self._second), self._layout()[1]):
                if cell.contains(event.position()):
                    self._select(field)
                    return
        super().mousePressEvent(event)

    def focusOutEvent(self, event):
        self._inspect = None
        super().focusOutEvent(event)


class RudderAngle(DataInstrument):
    """实舵与舵令对照。通道选择只发出舵号，显示的舵角仍由宿主提供。"""

    rudder_changed = Signal(str, arguments=["rudder_id"])
    _title = "M04"
    _fields = {"actual": "deg", "ordered": "deg?", "rudder_id": "str"}
    _defaults = {"port_limit": 35, "starboard_limit": 35, "rudder_ids": ()}
    _limits = {"port_limit": (.1, 180), "starboard_limit": (.1, 180)}
    _preferred = (420, 186)
    _minimum = (224, 112)

    def _validate_config(self, candidate):
        keys = candidate["rudder_ids"]
        if (not isinstance(keys, tuple) or not all(isinstance(k, str) and k for k in keys)
                or len(keys) != len(set(keys))):
            raise ValueError("请提供唯一的舵机编号序列")

    def _switch(self, direction):
        keys = self._config["rudder_ids"]
        current = self._value("rudder_id")
        if keys:
            index = keys.index(current) if current in keys else (-1 if direction > 0 else 0)
            target = keys[(index + direction) % len(keys)]
            if target != current:
                self.rudder_changed.emit(target)

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Left, Qt.Key_Right):
            if not event.isAutoRepeat():
                self._switch(1 if event.key() == Qt.Key_Right else -1)
            return
        super().keyPressEvent(event)

    def _tab(self):
        return QRectF(8, 4, min(140, self.width() * .35), self._hit_size())

    def mouseReleaseEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton and self._tab().contains(event.position()):
            self._switch(1)
            return
        super().mouseReleaseEvent(event)

    def _format(self, field):
        value = self._value(field)
        if field == "rudder_id" or value is None:
            return super()._format(field)
        if not value:
            return "0" + self._unit(field)
        side = self._text("left" if value < 0 else "right")
        limit = self._config["port_limit" if value < 0 else "starboard_limit"]
        flag = "↑ " if abs(value) > limit else ""
        return f"{flag}{side} {abs(value):g}{self._unit(field)}"

    def _draw(self, p, area):
        tab = self._tab()
        p.setPen(pen("instrument.actual"))
        p.setBrush(ink("instrument.actual", .09))
        p.drawRoundedRect(tab, T("radius.md"), T("radius.md"))
        label(p, tab, self._name("rudder_id") + " " + self._format("rudder_id"),
              "instrument.actual", "sm", weight="medium")
        compact = area.width() < 320 or area.height() < tab.bottom() + 130
        if compact:
            h = (area.height() - tab.bottom() - 4) / 2
            for i, field in enumerate(("actual", "ordered")):
                box = QRectF(12, tab.bottom() + 2 + i*h, area.width() - 24, h)
                label(p, box, self._name(field), "text.secondary", "sm", align=Qt.AlignLeft)
                value = self._format(field) if self.quality(field) == "valid" else self._text(self.quality(field))
                role = "instrument.actual" if not i else "instrument.selected"
                label(p, box, value, role, "lg", align=Qt.AlignRight, weight="medium")
            return
        left, right = self._config["port_limit"], self._config["starboard_limit"]
        center = area.center().x()
        half = center - 22
        y = (area.height() + tab.bottom() - 56) / 2
        p.setPen(pen("instrument.grid"))
        p.drawLine(QPointF(center-half, y), QPointF(center+half, y))
        for direction, limit, key in ((-1, left, "port"), (1, right, "starboard")):
            start = center - half if direction < 0 else center
            box = QRectF(start, tab.y(), half, tab.height())
            if direction < 0:
                box.setLeft(tab.right()+4)
            label(p, box, self._text(key), "text.secondary", "sm")
            step = next(s for s in (.1, .2, .5, 1, 2, 5, 10, 15, 20, 30, 45, 60, 90)
                        if s * half / limit >= 30)
            for i in range(1, int(limit / step * 5 + .0001) + 1):
                x = center + direction * half * i * step / (5 * limit)
                length = 9 if i % 5 == 0 else 4
                p.setPen(pen("text.secondary" if i % 5 == 0 else "border.strong"))
                p.drawLine(QPointF(x, y - length), QPointF(x, y + length))
                if i % 5 == 0:
                    label(p, QRectF(x - 17, y + 18, 34, 20), f"{i * step / 5:g}",
                          "text.secondary", "xs")
        p.setPen(pen("text.primary", 2))
        p.drawLine(QPointF(center, y - 18), QPointF(center, y + 12))
        label(p, QRectF(center - 14, y + 18, 28, 20), "0", "text.secondary", "xs")
        for i, field in enumerate(("actual", "ordered")):
            value = self._value(field)
            role = "instrument.selected" if i else "instrument.actual"
            if value is not None:
                frac = min(1, max(-1, value / (left if value < 0 else right)))
                x = center + half * frac
                if i:
                    p.setPen(pen(role, 1.6))
                    p.drawLine(QPointF(x, y - 15), QPointF(x, y - 3))
                    marker(p, QPointF(x, y), 0, 15, 6, hollow=True)
                else:
                    p.setPen(pen(role, 4))
                    p.drawLine(QPointF(center, y), QPointF(x, y))
                    marker(p, QPointF(x, y), 180, 5, 6)
            cell = QRectF(i * center, area.bottom() - 57, center, 54)
            readout(self, p, cell, field, wide=False, role=role)
