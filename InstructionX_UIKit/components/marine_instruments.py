# -*- coding: utf-8 -*-
"""航行仪表。输入由船载设备的外部适配器或其他宿主提供。"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from .._instruments.base import DataInstrument
from .._instruments.compass import Compass
from .._instruments.drawing import arc, delta, disc, ink, label, marker, pen, polar, ticks
from .._instruments.readouts import readout, split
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


class MarineSpeed(DataInstrument):
    """相同量程下对照定位和计程仪航速，保留独立时效和采样时刻。"""

    source_inspected = Signal(str, arguments=["field"])
    _title = "M02"
    _fields = {"speed_over_ground": "kt?", "speed_through_water": "kt?", "sog_source": "str", "stw_source": "str"}
    _defaults = {"max_kn": 15, "digits": 1}
    _limits = {"max_kn": (.01, 1e6), "digits": (0, 4)}
    _paired = (("speed_over_ground", "sog_source"), ("speed_through_water", "stw_source"))
    _preferred = (420, 196)
    _minimum = (224, 144)

    def __init__(self, parent=None, *, clock=None):
        self._inspect = None
        super().__init__(parent, clock=clock)

    def _validate_config(self, candidate):
        if type(candidate["digits"]) is not int:
            raise ValueError("小数位数必须是整数")

    def _format(self, field):
        value = self._value(field)
        if field not in ("speed_over_ground", "speed_through_water") or value is None:
            return super()._format(field)
        flag = "↑ " if value > self._config["max_kn"] else "↓ " if value < 0 else ""
        return flag + f"{value:.{self._config['digits']}f} " + self._text("unit.kn")

    def _select(self, index):
        self._inspect = index
        self.update()
        self.source_inspected.emit(self._paired[index][0])

    def mousePressEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton:
            self._select(int(event.position().y() >= self.height()/2))
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Up, Qt.Key_Down):
            self._select(int(event.key() == Qt.Key_Down))
        elif event.key() == Qt.Key_Escape and not self._details:
            self._inspect = None
            self.update()
        else:
            super().keyPressEvent(event)

    def _draw(self, p, area):
        gap = T("layout.gutter")
        row_height = area.height() / 2
        upper = self._config["max_kn"]
        for i, (key, device) in enumerate(self._paired):
            row = QRectF(gap, i*row_height, area.width()-2*gap, row_height)
            role = "primary" if i else "instrument.actual"
            compact = row.width() < 330
            value = self._value(key)
            if i == self._inspect:
                p.fillRect(row, ink("primary.subtle"))
            w = row.width() if compact else row.width()-124
            line = QRectF(row.x(), row.center().y()-28, w, 21)
            caption = self._name(key)
            source = self._value(device) or self._channels.readings[key].source
            y = row.center().y()+4
            label(p, line.adjusted(0, 0, -min(82, w*.4), 0), caption, scale="sm", align=Qt.AlignLeft)
            status = self.quality(key)
            number = self._format(key) if value is not None else self._text(status)
            if status == "suspect":
                number += " · " + self._text(status)
            if compact:
                label(p, line, number, role, "md", align=Qt.AlignRight, weight="medium")
            else:
                label(p, line, source, "text.secondary", "sm", align=Qt.AlignRight)
                label(p, row, number, role, "title.md", align=Qt.AlignRight, weight="semibold")
            h = 7 if compact else 11
            bar = QRectF(row.x(), y, w, h)
            p.setBrush(ink("bg.muted"))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(bar, h/3, h/3)
            if value is not None:
                width = w * min(1., max(0., value/upper))
                p.setBrush(ink(role))
                p.drawRoundedRect(QRectF(row.x(), y, width, h), h/3, h/3)
                p.setPen(pen("text.primary", 1.5))
                p.drawLine(QPointF(row.x()+width, y-3), QPointF(row.x()+width, y+h+3))
            if i == self._inspect:
                sample = self._channels.readings[key].sampled_at
                note = (source or self._text("blank"))+" · "+(sample.isoformat() if sample else self._text("blank"))
                label(p, QRectF(row.x(), y+h+1, row.width(), 18), note,
                      "text.secondary", "xs", align=Qt.AlignLeft)
            elif row.height() > 88:
                for n in range(6):
                    x = row.x()+w*n/5
                    label(p, QRectF(x-18, y+h+3, 36, 18), f"{upper*n/5:g}", "text.secondary", "xs")
        p.setPen(pen("border"))
        p.drawLine(QPointF(gap, row_height), QPointF(area.width()-gap, row_height))


class RateOfTurn(DataInstrument):
    """船首转向率，右正左负。默认输入为度每分，允许显式标注的度每秒。"""

    source_inspected = Signal(str, arguments=["field"])
    _title = "M03"
    _fields = {"rate_of_turn": "deg_min", "derived": "bool"}
    _defaults = {"limit": 30, "major_step": 10}
    _limits = {"limit": (.1, 1e6), "major_step": (.01, 1e6)}

    def _validate_config(self, candidate):
        if not 1 <= candidate["limit"] / candidate["major_step"] <= 60:
            raise ValueError("主分度需匹配量程")

    def _angle(self):
        rate = self._value("rate_of_turn")
        if rate is not None:
            return min(74, max(-74, 74 * rate / self._config["limit"]))
        return None

    def _format(self, field):
        v = self._value(field)
        if v is None:
            return super()._format(field)
        if field == "derived":
            return self._text("derived" if v else "measured")
        flag = ("↑ " if v > 0 else "↓ ") if abs(v) > self._config["limit"] else ""
        return flag + f"{v:+g} " + self._unit(field)

    def _describe(self, field):
        text = super()._describe(field)
        at = self._channels.readings[field].sampled_at
        return text + (" · " + at.isoformat() if at else "")

    def keyPressEvent(self, event):
        inspect = event.key() in (Qt.Key_Enter, Qt.Key_Return) and not self._details
        super().keyPressEvent(event)
        if inspect and self._details:
            self.source_inspected.emit("rate_of_turn")

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._details = not self._details
            self.update()
            if self._details:
                self.source_inspected.emit("rate_of_turn")
            return
        super().mouseReleaseEvent(event)

    def _draw(self, p, area):
        face, cells, wide = split(area.adjusted(8, 8, -8, -8), 2)
        r = min(face.width()*.43, face.height()*.76)
        center = QPointF(face.center().x(), face.center().y() + r*.4)
        if r > 8:
            arc(p, center, r, -74, 148, "instrument.grid")
            upper, step = self._config["limit"], self._config["major_step"]
            count = int(upper / step)
            for i in range(-count*5, count*5+1):
                a = 74*i*step/(5*upper)
                length = r * (.1 if not i%5 else .04)
                p.setPen(pen("text.secondary", 1.6 if not i%5 else 1))
                p.drawLine(polar(center, r, a), polar(center, r-length, a))
                if i % (5*max(1, int(count*26/r)+1)) == 0:
                    pt = polar(center, r*.76, a)
                    label(p, QRectF(pt.x()-18, pt.y()-10, 36, 20), f"{abs(i*step/5):g}", scale="sm")
            angle = self._angle()
            if angle is not None:
                arc(p, center, r+6, 0, angle, "instrument.actual", 3)
                p.setPen(pen("instrument.actual", 3))
                p.drawLine(center, polar(center, r*.82, angle))
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(center, 6))
            for i, key in ((-1, "left"), (1, "right")):
                label(p, QRectF(center.x()+i*r*.88-24, center.y()-10, 48, 20),
                      self._text(key), "text.secondary", "sm")
        angle = self._angle()
        title = self._name("rate_of_turn")
        if angle is not None and wide:
            title += " · " + self._text("steady" if angle == 0 else "turn_right" if angle > 0 else "turn_left")
        readout(self, p, cells[0], "rate_of_turn", wide=wide, role="instrument.actual", caption=title)
        readout(self, p, cells[1], "derived", wide=wide, caption=self._text("source"))
