# -*- coding: utf-8 -*-
"""航行仪表。输入由船载设备的外部适配器或其他宿主提供。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta, timezone
from math import cos, degrees, hypot, radians, sin, tan

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPolygonF
from PySide6.QtWidgets import QPlainTextEdit

from .._instruments.base import DataInstrument, PanelInstrument
from .._instruments.indexed import IndexedSelection, RecordRows
from .._instruments.geo import coordinates, east_north
from .._instruments.channels import finite, interval, member, sequence
from .._instruments.vectors import DirectionView, compass_ring, vessel, vector
from .._instruments.axis import AxisSelection, ColumnAxes
from .._instruments.device import DeviceSelector
from .._instruments.layers import BadgeHost, ComparisonHost, DataLayer
from .._instruments.sample_curve import SampleCurve
from .._instruments.scales import rail
from .._instruments.systems import breaker, tank, valve
from .._instruments.compass import Compass
from .._instruments.zones import zone as _zone
from .._instruments.drawing import arc, bearing_distance, clipped, delta, disc, ink, label, marker, pen, polar, segment_distance, ticks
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
    _defaults = {"port_limit": 35, "starboard_limit": 35, "rudder_ids": (), "show_order": True}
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

    def _scale_marks(self, p, tab, center, half, y, left, right):
        p.setPen(pen("instrument.grid"))
        p.drawLine(QPointF(center-half, y), QPointF(center+half, y))
        for direction, limit, key in ((-1, left, "port"), (1, right, "starboard")):
            start = center - half if direction < 0 else center
            box = QRectF(start, tab.y(), half, tab.height())
            if direction < 0:
                box.setLeft(tab.right()+4)
            label(p, box, self._text(key), "text.secondary", "sm", static=True)
            step = next(s for s in (.1, .2, .5, 1, 2, 5, 10, 15, 20, 30, 45, 60, 90)
                        if s * half / limit >= 30)
            for i in range(1, int(limit / step * 5 + .0001) + 1):
                x = center + direction * half * i * step / (5 * limit)
                length = 9 if i % 5 == 0 else 4
                p.setPen(pen("text.secondary" if i % 5 == 0 else "border.strong"))
                p.drawLine(QPointF(x, y - length), QPointF(x, y + length))
                if i % 5 == 0:
                    label(p, QRectF(x - 17, y + 18, 34, 20), f"{i * step / 5:g}",
                          "text.secondary", "xs", static=True)
        p.setPen(pen("text.primary", 2))
        p.drawLine(QPointF(center, y - 18), QPointF(center, y + 12))
        label(p, QRectF(center - 14, y + 18, 28, 20), "0", "text.secondary", "xs", static=True)

    def _draw(self, p, area):
        tab = self._tab()
        left, right = self._config["port_limit"], self._config["starboard_limit"]
        center = area.center().x()
        half = center - 22
        y = (area.height() + tab.bottom() - 56) / 2
        compact = area.width() < 320 or area.height() < tab.bottom() + 130
        if not compact:
            self._static.base(p, self, (left, right, tab),
                              lambda q: self._scale_marks(q, tab, center, half, y, left, right))
        p.setPen(pen("instrument.actual"))
        p.setBrush(ink("instrument.actual", .09))
        p.drawRoundedRect(tab, T("radius.md"), T("radius.md"))
        label(p, tab, self._name("rudder_id") + " " + self._format("rudder_id"),
              "instrument.actual", "sm", weight="medium")
        fields = ("actual", "ordered") if self._config["show_order"] else ("actual",)
        if area.height() < 96 and area.width() >= 360:
            width = (area.width()-tab.right()) / len(fields)
            for i, field in enumerate(fields):
                box = QRectF(tab.right()+i*width, 0, width, area.height())
                readout(self, p, box, field, wide=False,
                        role="instrument.selected" if i else "instrument.actual")
            return
        if compact:
            h = (area.height() - tab.bottom() - 4) / 2
            for i, field in enumerate(fields):
                box = QRectF(12, tab.bottom() + 2 + i*h, area.width() - 24, h)
                label(p, box, self._name(field), "text.secondary", "sm", align=Qt.AlignLeft)
                value = self._format(field) if self.quality(field) == "valid" else self._text(self.quality(field))
                role = "instrument.actual" if not i else "instrument.selected"
                label(p, box, value, role, "lg", align=Qt.AlignRight, weight="medium")
            return
        for i, field in enumerate(fields):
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

    def _update_data(self):
        if self.height() < 200:
            self._update_marks(None)
            return
        # 两条读数各自居中。取数设备、源时间、上下越界和缺测文案也在带内。
        self._update_marks(self._inspect, *(QRectF(0, self.height()*y-36, self.width(), 80)
                                           for y in (.25, .75)))

    def _draw(self, p, area):
        gap = T("layout.gutter")
        if area.height() < 130:
            w = area.width() / 2
            for i, (field, source) in enumerate(self._paired):
                cell = QRectF(i*w, 0, w, area.height())
                readout(self, p, cell, field, wide=False, role="primary" if i else "instrument.actual",
                        caption=self._format(source) if i == self._inspect else self._name(field))
            return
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

    def _scale_marks(self, p, center, r):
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
                label(p, QRectF(pt.x()-18, pt.y()-10, 36, 20), f"{abs(i*step/5):g}", scale="sm", static=True)

    def _draw(self, p, area):
        if area.height() < 124:
            fields = (("rate_of_turn", self._name("rate_of_turn")), ("derived", self._text("source")))
            for i, (field, name) in enumerate(fields):
                readout(self, p, QRectF(i*area.width()/2, 0, area.width()/2, area.height()),
                        field, wide=False, caption=name, role="instrument.actual" if not i else "text.primary")
            return
        face, cells, wide = split(area.adjusted(8, 8, -8, -8), 2)
        r = min(face.width()*.43, face.height()*.76)
        center = QPointF(face.center().x(), face.center().y() + r*.4)
        if r > 8:
            self._static.base(p, self, (center, r), lambda painter: self._scale_marks(painter, center, r))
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


class Depth(BadgeHost, DataInstrument):
    """按宿主指定的基准展示水深。显示换算不应用任何传感器偏移。"""

    unit_changed = Signal(str, arguments=["unit"])
    _title = "M05"
    _fields = {"depth": "m", "reference": "str", "transducer_id": "str"}
    _defaults = {"unit": "m", "digits": 1}
    _choices = {"unit": ("m", "ft")}
    _limits = {"digits": (0, 4)}
    _preferred = (420, 260)
    _minimum = (224, 160)

    def _validate_config(self, candidate):
        if type(candidate["digits"]) is not int:
            raise ValueError("小数位数必须是整数")

    def _toggle(self):
        unit = "m" if self._config["unit"] == "ft" else "ft"
        self.set_config(unit=unit)
        self._accessible()
        self.unit_changed.emit(unit)

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Space):
            if not event.isAutoRepeat():
                self._toggle()
        else:
            super().keyPressEvent(event)

    def mouseReleaseEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton:
            self._toggle()
            return
        super().mouseReleaseEvent(event)

    def _format(self, field):
        value = self._value(field)
        if value is None:
            return super()._format(field)
        if field == "reference":
            return self._text(value) if value in ("keel", "waterline", "surface", "transducer") else value
        if field == "depth":
            unit = self._config["unit"]
            depth = value if unit == "m" else value/.3048
            return f"{depth:.{self._config['digits']}f} " + self._text("unit."+unit)
        return super()._format(field)

    def _depth_origin(self):
        known = self._value("depth", trusted=True) is not None
        baseline = self._value("reference", trusted=True)
        origin = {"surface": .30, "waterline": .30, "keel": .43, "transducer": .455}.get(baseline)
        return known, origin if known else None

    def _update_data(self):
        if self.width() < 400 or self.height() < 186 or self._layers:
            self._update_marks(None)
            return
        face, cells, _ = split(QRectF(self.rect()).adjusted(8, 8, -8, -8), 3, breakpoint=370)
        known, start = self._depth_origin()
        if start is not None:
            y = face.y()+face.height()*(start+.87)/2
            cells.append(QRectF(face.x()-2, y-18, .83*face.width()+4, 36))
        self._update_marks((known, start), *cells)

    def _draw(self, p, area):
        area = area.adjusted(0, 0, 0, -self._value_band())
        content = area.adjusted(8, 8, -8, -8)
        if area.width() < 400 or area.height() < 186:
            for i, key in enumerate(self._fields):
                h = content.height()/3
                box = QRectF(content.left(), content.top()+i*h, content.width(), h)
                label(p, box, self._name(key), "text.secondary", "sm", align=Qt.AlignLeft)
                value = self._format(key) if self._value(key) is not None else self._text(self.quality(key))
                label(p, box.adjusted(60, 0, 0, 0), value, "instrument.actual" if i == 0 else "text.primary",
                      "title.sm", weight="medium", align=Qt.AlignRight)
            return
        face, cells, wide = split(content, 3, breakpoint=370)
        known, start = self._depth_origin()
        self._static.base(p, self, (face, known, start), lambda q: self._depth_chart(q, face, known, start))
        if start is not None:
            rect = QRectF(face.x(), face.y()+face.height()*(start+.87)/2-14, .83*face.width()-12, 28)
            label(p, rect, self._format("depth"), "instrument.actual", "title.md",
                  align=Qt.AlignRight, weight="medium")
        for key, cell in zip(self._fields, cells):
            readout(self, p, cell, key, wide=wide, role="instrument.actual" if key == "depth" else "text.primary")

    def _depth_chart(self, p, face, known, start):
        p.save()
        p.translate(face.topLeft())
        w, h = face.width(), face.height()
        at = lambda x, y: QPointF(w*x, h*y)
        water = .30
        p.fillRect(QRectF(0, h*water, w, h*(1-water)), ink("instrument.scope"))
        p.setPen(pen("text.secondary", 1.5))
        p.setBrush(ink("bg.muted"))
        p.drawRect(QRectF(.17*w, .10*h, .17*w, .15*h))
        p.drawRect(QRectF(.20*w, .055*h, .11*w, .045*h))
        p.setBrush(ink("primary.subtle"))
        p.setPen(pen("text.primary", 1.8))
        p.drawPolygon(QPolygonF([at(.05,.23), at(.79,.23), at(.68,.43), at(.16,.43), at(.1,.38)]))
        p.setPen(pen("primary", 2))
        p.drawLine(at(0, water), at(1, water))
        p.fillRect(QRectF(w*.37, h*.43, w*.065, h*.025), ink("instrument.actual"))
        if known:
            p.setBrush(ink("instrument.ground", .35))
            p.setPen(pen("instrument.draft"))
            p.drawPolygon(QPolygonF([at(0,.9), at(.17,.85), at(.47,.91), at(.71,.88),
                                     at(.89,.87), at(1,.83), at(1,1), at(0,1)]))
        if start is not None:
            y0 = h*start
            y1 = h*.87
            x = .83*w
            p.setPen(pen("instrument.actual", 1.5))
            p.drawLine(QPointF(x, y0), QPointF(x, y1))
            for i in range(5):
                y = y0 + (y1-y0)*i/4
                p.drawLine(QPointF(x-5, y), QPointF(x+5, y))
            p.setPen(pen("text.secondary", 1, True))
            p.drawLine(QPointF(w*.4, y0), QPointF(x+8, y0))
            p.drawLine(QPointF(w*.4, y1), QPointF(x+8, y1))
        p.restore()


class SteeringMode(DataInstrument):
    """只展示最近一次操舵反馈，不根据目标或权限推断当前模式。"""

    feedback_inspected = Signal(str, arguments=["mode"])
    _title = "M06"
    _fields = {"mode": "str", "control_source": "str", "active_target": "deg?", "target_type": "str", "feedback_at": "datetime"}
    _defaults = {"show_station": True, "time_zone": "UTC", "compact_bar": False}
    _preferred = (488, 200)
    _minimum = (224, 170)
    _modes = {"manual": "manual", "heading": "heading_hold", "track": "track_hold"}

    def _validate_config(self, candidate):
        _zone(candidate["time_zone"])

    def _format(self, field):
        value = self._value(field)
        if field == "mode":
            return self._text(self._modes.get(value, "unknown"))
        if value is None:
            return super()._format(field)
        if field == "feedback_at":
            name = self._config["time_zone"]
            zone = _zone(name)
            return value.astimezone(zone).strftime("%H:%M:%S %Z")
        if field == "active_target":
            return f"{round(value)%360:03d}{self._unit(field)} " + (self._value("target_type") or "")
        return super()._format(field)

    def _inspect(self):
        if self._details:
            self.feedback_inspected.emit(self._value("mode") or "")

    def keyPressEvent(self, event):
        before = self._details
        super().keyPressEvent(event)
        if not before and self._details:
            self._inspect()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._details = not self._details
            self._inspect()
            self.update()
            return
        super().mouseReleaseEvent(event)

    def _draw(self, p, area):
        gap = T("layout.inline.gap")
        rect = area.adjusted(gap, gap, -gap, -gap)
        keys = ("mode", "active_target", "control_source", "feedback_at")
        if not self._config["show_station"]:
            keys = tuple(k for k in keys if k != "control_source")
        if self._config["compact_bar"]:
            width = rect.width()/len(keys)
            for i, key in enumerate(keys):
                box = QRectF(rect.left()+width*i, rect.top(), width, rect.height())
                label(p, box, self._format(key), "instrument.actual" if key == "mode"
                      else "instrument.selected" if key == "active_target" else "text.primary",
                      "md", weight="semibold")
            return
        compact = rect.width() < 390
        h = min(self._hit_size(), rect.height()*.26)
        if not compact:
            step = (rect.width()+gap)/4
            selected = self._modes.get(self._value("mode"), "unknown")
            for i, title in enumerate((*self._modes.values(), "unknown")):
                box = QRectF(rect.left()+step*i, rect.top(), step-gap, h)
                p.setBrush(ink("primary.subtle" if title == selected else "bg.muted"))
                p.setPen(pen("instrument.actual") if title == selected else Qt.NoPen)
                p.drawRoundedRect(box, T("radius.sm"), T("radius.sm"))
                label(p, box, self._text(title), "instrument.actual" if title == selected else "text.secondary",
                      "sm", weight="medium")
            rect.adjust(0, h+gap, 0, 0)
        for i, field in enumerate(keys):
            if compact:
                step = rect.height()/len(keys)
                row = QRectF(rect.left(), rect.top()+step*i, rect.width(), step)
                label(p, row, self._name(field), "text.secondary", "sm", align=Qt.AlignLeft)
                label(p, row.adjusted(64, 0, 0, 0), self._format(field), align=Qt.AlignRight, weight="medium")
            else:
                w = rect.width()/2
                row = QRectF(rect.x()+i%2*w, rect.y()+i//2*rect.height()/2, w, rect.height()/2)
                readout(self, p, row, field, role="instrument.selected" if field == "active_target"
                        else "instrument.actual" if field == "mode" else "text.primary")


class Wind(DirectionView):
    """真风与视风按各自来源展示，箭头始终从来向指向盘心。"""

    wind_kind_changed = Signal(str, arguments=["kind"])
    _title = "M07"
    _fields = {"winds": "record[]"}
    _defaults = {"kind": "true", "digits": 1}
    _choices = {"kind": ("true", "apparent")}
    _limits = {"digits": (0, 4)}
    _incoming = True

    def available_kinds(self) -> tuple:
        """当前接入且编号唯一的风型。缺测或重复的记录不参与切换。"""
        return tuple(k for k in self._choices["kind"] if self._sample(k) is not None)

    def _sample(self, kind):
        rows = sequence(self._value("winds", trusted=True))
        found = [row for row in rows if isinstance(row, Mapping) and row.get("kind") == kind]
        return found[0] if len(found) == 1 else None

    def _cycle(self):
        keys = self.available_kinds()
        kind = self._config["kind"]
        other = "true" if kind == "apparent" else "apparent"
        if other in keys:
            self.set_config(kind=other)
            self.wind_kind_changed.emit(other)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self._cycle()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._face()[1][0].contains(event.position()):
            self._cycle()
            return
        super().mousePressEvent(event)

    def _configured(self, previous):
        self._accessible()
        self._set_availability()

    def _set_availability(self):
        self.setToolTip(self._summary())

    def _changed(self, previous):
        self._set_availability()

    def _retranslate(self):
        super()._retranslate()
        self._set_availability()

    def _vector_info(self):
        kind = self._config["kind"]
        data = self._sample(kind) or {}
        now = self._now()
        direction, state = member(data.get("from_angle"), "deg", now, trusted=True)
        speed, quality = member(data.get("speed"), "kt", now, trusted=True)
        ref, _ = member(data.get("angle_ref"), "str", now, trusted=True)
        base, _ = member(data.get("speed_ref"), "str", now, trusted=True)
        if self.quality("winds") != "valid":
            state = quality = self.quality("winds")
        if speed is not None and speed < 0:
            speed, quality = None, "invalid"
        speed_text = self._text(quality) if speed is None else (
            f"{speed:.{self._config['digits']}f} "+self._text("unit.kn"))
        direction_text = self._text(state) if direction is None else (
            f"{round(direction)%360:03}"+self._text("unit.deg", "°")+" "+(ref or self._text("blank")))
        basis = self._text("wind_"+base) if base in ("ground", "water") else base or self._text("blank")
        kind_text = self._text("wind_"+kind)
        if not data:
            kind_text += " · "+self._text(state)
        return (direction if speed and speed > 0 else None), ref, (
            (self._text("wind_type")+" · "+basis, kind_text),
            (self._text("wind_from"), direction_text),
            (self._text("wind_speed"), speed_text),
        )

    def _summary(self):
        rows = self._vector_info()[2]
        available = self.available_kinds()
        missing = [self._text("wind_"+key)+" "+self._text("missing")
                   for key in self._choices["kind"] if key not in available]
        return " · ".join([*(a+" "+b for a, b in rows), *missing])

    def _draw_details(self, p, area):
        for i, key in enumerate(self._choices["kind"]):
            box = QRectF(area.x(), area.y()+i*area.height()/2, area.width(), area.height()/2)
            state = "valid" if key in self.available_kinds() else "missing"
            label(p, box, self._text("wind_"+key)+" · "+self._text(state),
                  "text.primary" if state == "valid" else "text.secondary")


class Current(DirectionView):
    """流向从中心指向去向。零流速保留数字，撤下方向箭头。"""

    source_inspected = Signal(str, arguments=["field"])
    _title = "M08"
    _fields = {"set_angle": "deg?", "drift": "kt", "reference": "str", "source": "str"}
    _defaults = {"show_streamlines": True, "digits": 1}
    _limits = {"digits": (0, 4)}

    def _vector_info(self):
        drift = self._value("drift", trusted=True)
        angle = self._value("set_angle", trusted=True)
        ref = self._value("reference", trusted=True)
        if drift is None or drift <= 0:
            angle = None
        text = self._text("steady_water") if drift == 0 else self._text("blank")
        if angle is not None:
            text = f"{round(angle)%360:03}"+self._unit("set_angle")+" "+(ref or self._text("blank"))
        elif drift and self.quality("set_angle") != "valid":
            text = self._text(self.quality("set_angle"))
        speed = self._text(self.quality("drift")) if drift is None else (
            f"{drift:.{self._config['digits']}f} "+self._text("unit.kn") if drift >= 0 else self._text("invalid"))
        return angle, ref, ((self._name("set_angle"), text), (self._name("drift"), speed),
                            (self._name("source"), self._format("source")))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._face()[1][0].contains(event.position()):
            self._details = True
            self.source_inspected.emit("set_angle")
            self.update()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        before = self._details
        super().keyPressEvent(event)
        if not before and self._details:
            self.source_inspected.emit("set_angle")


class LegProgress(DataInstrument):
    """在同一航段中区分计划方向与到目标的方位。仅在外部提供进度时标船位。"""

    leg_inspected = Signal(str, arguments=["leg_id"])
    _title = "M09"
    _fields = {"leg_id": "str", "origin": "str", "target": "str", "remaining": "nm", "eta": "datetime?", "planned": "deg", "bearing": "deg", "ref": "str", "fraction": "float?"}
    _defaults = {"time_zone": "UTC", "distance_digits": 1}
    _limits = {"distance_digits": (0, 5)}
    _preferred = (588, 300)
    _minimum = (262, 204)

    def _validate_config(self, options):
        if type(options["distance_digits"]) is not int:
            raise ValueError("小数位应为整数")
        _zone(options["time_zone"])

    def _format(self, field):
        value = self._value(field)
        if value is None:
            return super()._format(field)
        if field == "remaining":
            return f"{value:.{self._config['distance_digits']}f} "+self._unit(field)
        if field == "eta":
            return value.astimezone(_zone(self._config["time_zone"])).strftime("%H:%M %Z")
        if field in ("planned", "bearing"):
            ref = self._value("ref") or self._text("blank")
            return f"{round(value)%360:03}"+self._unit(field)+" "+ref
        return super()._format(field)

    def _inspect(self):
        identifier = self._value("leg_id", trusted=True)
        if identifier:
            self.leg_inspected.emit(identifier)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._details = not self._details
            self.update()
            if self._details:
                self._inspect()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        before = self._details
        super().keyPressEvent(event)
        if self._details and not before:
            self._inspect()

    def _draw(self, p, area):
        gap = T("layout.inline.gap")
        region = area.adjusted(gap, gap, -gap, -gap)
        wide = region.width() >= 464
        face, cells, wide = split(region, 4 if wide else 2, breakpoint=464, side=184)
        p.fillRect(face, ink("bg.muted"))
        for i in range(1, 6):
            p.setPen(pen("border"))
            x = face.x()+face.width()*i/6
            p.drawLine(QPointF(x, face.top()), QPointF(x, face.bottom()))
            y = face.top()+face.height()*i/6
            p.drawLine(QPointF(face.left(), y), QPointF(face.right(), y))
        left = QPointF(face.x()+46, face.center().y()+face.height()*.11)
        right = QPointF(face.right()-46, face.center().y()-face.height()*.11)
        if self._value("origin", trusted=True) and self._value("target", trusted=True):
            p.setPen(pen("instrument.grid", 2, True))
            p.drawLine(left, right)
            t = self._value("fraction", trusted=True)
            if t is not None and 0 <= t <= 1:
                boat = left + (right-left)*t
                p.setPen(pen("instrument.actual", 3))
                p.drawLine(left, boat)
                p.setPen(pen("instrument.selected", 2))
                p.drawLine(boat, right)
                vessel(p, boat, 14, bearing_distance(left, right)[0])
        for point, key in ((left, "origin"), (right, "target")):
            p.setBrush(ink("bg.base"))
            p.setPen(pen("text.primary", 2))
            if self._value(key):
                p.drawEllipse(disc(point, 6))
            label(p, QRectF(point.x()-46, point.y()+9, 92, 22), self._format(key), weight="medium")
        label(p, QRectF(face.x()+8, face.y(), face.width()-16, 24),
              self._name("leg_id")+" · "+self._format("leg_id"), "text.secondary", "sm", align=Qt.AlignLeft)
        for key, box in zip(("remaining", "eta", "planned", "bearing"), cells):
            readout(self, p, box, key, wide=wide, role={"remaining": "instrument.actual",
                    "bearing": "instrument.selected"}.get(key, "text.primary"))


class CrossTrackError(DataInstrument):
    """航线保持在中心，船标标示实际偏离侧。量程只改变显示比例。"""

    span_changed = Signal(float, arguments=["half_span"])
    _title = "M10"
    _fields = {"distance": "nm", "side": "str", "leg_id": "str"}
    _defaults = {"half_span": .5, "unit": "NM"}
    _choices = {"unit": ("NM", "m")}
    _limits = {"half_span": (.00001, 1e6)}
    _preferred = (500, 258)
    _minimum = (240, 202)

    def _span(self, factor):
        value = min(1e6, max(.00001, self._config["half_span"]*factor))
        if self._config["half_span"] != value:
            self.set_config(half_span=value)
            self.span_changed.emit(value)

    def _buttons(self):
        h = self._hit_size()
        return (QRectF(4, self.height()-h-4, h, h), QRectF(self.width()-h-4, self.height()-h-4, h, h))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._details:
            for button, factor in zip(self._buttons(), (.5, 2)):
                if button.contains(event.position()):
                    self._span(factor)
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            self._span(.5 if key == Qt.Key_Minus else 2)
        else:
            super().keyPressEvent(event)

    def _distance(self, value):
        unit = self._config["unit"]
        return f"{value*(1852 if unit == 'm' else 1):.6g} "+self._text("unit."+unit)

    def _format(self, field):
        value = self._value(field)
        if field == "distance" and value is not None:
            return self._distance(value) if value >= 0 else self._text("invalid")
        if field == "side" and value is not None:
            return self._text("xte_"+value) if value in ("port", "starboard", "center") else self._text("invalid")
        return super()._format(field)

    def _fraction(self):
        value = self._value("distance", trusted=True)
        side = self._value("side", trusted=True)
        if value == 0:
            return 0
        if value is None or value < 0 or side not in ("port", "starboard"):
            return None
        return value/self._config["half_span"] * (1 if side == "starboard" else -1)

    def _draw(self, p, area):
        gap = T("layout.inline.gap")
        bar = area.adjusted(gap*2, 46, -gap*2, -self._hit_size()-12)
        center, half = bar.center(), bar.width()/2-12
        pos = self._fraction()
        distance = self._format("distance")
        if pos is not None and abs(pos) > 1:
            distance += " · "+self._text("above")
        side = self._text("xte_center") if pos == 0 else self._format("side")
        label(p, QRectF(4, 4, area.width()-8, 24), side+"   "+distance,
              "instrument.actual", "title.md", weight="semibold")
        label(p, QRectF(4, 26, area.width()-8, 20), self._format("leg_id"), "text.secondary", "sm")
        p.setPen(pen("instrument.selected", 1.5, True))
        p.drawLine(QPointF(center.x(), bar.y()), QPointF(center.x(), bar.bottom()))
        p.setPen(pen("text.secondary"))
        p.drawLine(center-QPointF(half, 0), center+QPointF(half, 0))
        for i in range(-5, 6):
            x = center.x()+i*half/5
            p.drawLine(QPointF(x, center.y()-6), QPointF(x, center.y()+6))
        if pos is not None:
            point = center+QPointF(min(1, max(-1, pos))*half, 0)
            p.setPen(pen("instrument.actual", 4))
            p.drawLine(center, point)
            vessel(p, point, min(29, bar.height()*.31))
        minus, plus = self._buttons()
        for item, text in zip((minus, plus), ("−", "+")):
            p.fillRect(item, ink("primary.subtle"))
            label(p, item, text, "primary", "title.lg")
        label(p, QRectF(minus.right(), minus.y(), plus.x()-minus.right(), minus.height()),
              self._text("range")+" ±"+self._distance(self._config["half_span"]), "text.secondary")


class PropulsionMonitor(ComparisonHost, IndexedSelection, PanelInstrument):
    """按轴系并排或逐行展示车令、实测转速和旋向。"""

    shaft_selected = Signal(str, arguments=["shaft_id"])
    _title = "M11"
    _fields = {"shafts": "record[]"}
    _defaults = {"rpm_max": 150, "show_rotation": True}
    _limits = {"rpm_max": (.01, 1e7)}
    _id_column = "shafts"
    _record_key = "id"
    _selection_signal = "shaft_selected"
    _column_width = 230
    _minimum = (240, 204)
    _preferred = (668, 290)

    def _boxes(self):
        if self.width() >= 490 or not self._index:
            return super()._boxes()
        gap = T("layout.inline.gap")
        h = self.height()-gap*2
        count = min(len(self._index), max(1, (h-self._hit_size())//146))
        keys = tuple(self._index)
        start = min(len(keys)-count, keys.index(self._selected)//count*count)
        if count < len(keys):
            h -= self._hit_size()
        step = (h+gap)/count
        return {k: QRectF(gap, gap+i*step, self.width()-2*gap, step-gap)
                for i, k in enumerate(keys[start:start+count])}

    def _feedback(self, key):
        valid, state = self._at(key, "valid", "bool")
        value, quality = self._at(key, "speed", "rpm")
        if not valid or state != "valid":
            return None, self._text("invalid" if valid is False else state)
        if value is None or quality != "valid":
            return None, self._text(quality)
        text = self._cell(key, "speed", "rpm")
        if abs(value) > self._config["rpm_max"]:
            text += " "+self._text("above")
        return value, text

    def _summary(self):
        return " · ".join(" ".join((k, self._cell(k, "order", "str"), self._feedback(k)[1],
                                    self._cell(k, "rotation", "str"))) for k in self._index) or super()._summary()

    def _draw_column(self, p, box, key, chosen):
        w, h = box.width(), box.height()
        role = "instrument.actual" if chosen else "text.primary"
        value, text = self._feedback(key)
        order = self._cell(key, "order", "str")
        rotation = self._at(key, "rotation", "str")[0]
        label(p, QRectF(box.x(), box.y(), w*.37, 24), key, role, "title.sm",
              weight="semibold", align=Qt.AlignLeft)
        label(p, QRectF(box.x()+w*.37, box.y(), w*.63, 24),
              self._text("shaft_order")+" "+order, "text.secondary", align=Qt.AlignRight)
        face = box.adjusted(0, 26, -w*.55, -36)
        center = face.center()
        r = max(6., min(face.width(), face.height())*.39)
        sign = -1 if rotation == "ccw" else 1
        p.save()
        p.translate(center)
        for _ in range(4):
            p.rotate(90)
            p.setPen(pen(role, 1.5))
            p.setBrush(ink(role, .12))
            p.drawPolygon(QPolygonF([QPointF(sign*x*r, y*r) for x, y in
                                     ((0, -.1), (.07, -.74), (.36, -.86), (.61, -.62), (.55, -.4), (.2, -.07))]))
        p.setBrush(ink("bg.base"))
        p.drawEllipse(disc(QPointF(), r*.18))
        p.restore()
        show = self._config["show_rotation"]
        if show and value and rotation in ("cw", "ccw"):
            arc(p, center, r*1.15, 0, 76*sign, role, 1.6)
            marker(p, polar(center, r*1.15, 76*sign), -14*sign, 0, 4, role=role)
        right = box.adjusted(w*.45, 24, 0, -36)
        row = QRectF(right.x(), right.y(), right.width(), right.height()/3)
        label(p, row, self._text("shaft_speed"), "text.secondary", "sm")
        label(p, row.translated(0, row.height()), text, role, "title.lg" if h >= 178 else "md", weight="semibold")
        if show:
            caption = self._text("shaft_stop") if value == 0 else self._text("blank")
            if value and rotation in ("cw", "ccw"):
                caption = self._text("shaft_"+rotation)
            label(p, row.translated(0, row.height()*2), caption, "text.secondary", "sm")
        limit = self._config["rpm_max"]
        track = QRectF(box.x()+10, box.bottom()-31, w-20, 7)
        p.fillRect(track, ink("border.strong"))
        if value is not None:
            p.fillRect(QRectF(track.x(), track.y(), track.width()*min(1., abs(value)/limit), 7), ink(role))
        if chosen and self._expanded:
            label(p, track.adjusted(-10, 10, 10, 24), key+" · "+order+" · "+text, scale="sm")
        else:
            for i in range(4):
                x = track.x()+track.width()*i/3
                label(p, QRectF(x-24, track.bottom()+1, 48, 21), f"{limit*i/3:g}", "text.secondary", "sm")


class VoyageLegTable(RecordRows, DataInstrument):
    """航段列表。实心底色跟随宿主的执行航段，边标表示本地浏览项。"""

    leg_selected = Signal(str, arguments=["leg_id"])
    _title = "M12"
    _fields = {"revision": "str", "active": "str", "legs": "record[]", "draft": "str?"}
    _defaults = {"coord_format": "dm", "course_ref": "T"}
    _choices = {"coord_format": ("dm", "decimal"), "course_ref": ("T", "M")}
    _id_column = "legs"
    _selection_signal = "leg_selected"
    _head_height = 70
    _title_height = 40
    _row_height = 40
    _foot_height = 58
    _preferred = (702, 332)
    _minimum = (266, 236)
    _compact_width = 542

    def _changed(self, previous):
        follow = self._selected not in self._index or self._selected == getattr(self, "_active_leg", None)
        super()._changed(previous)
        self._active_leg = self._value("active", trusted=True)
        if follow and self._active_leg in self._index:
            self._selected = self._active_leg

    def _heading(self):
        text = self._name("revision")+" "+self._format("revision")
        if self._value("draft"):
            text += "   ·   "+self._name("draft")+" "+self._format("draft")
        return text

    def _point(self, key):
        point, state = self._at(key, "end", "point")
        if point is None or state != "valid":
            return self._text(state), self._text(state)
        return coordinates(self, point, self._config["coord_format"])

    def _course(self, key):
        course, state = self._at(key, "course", "deg")
        if state != "valid":
            return self._text(state)
        return f"{round(course)%360:03d}"+self._text("unit.deg", "°")+" "+self._config["course_ref"]

    def _summary(self):
        key = self._selected
        if not key:
            return super()._summary()
        return " · ".join((self._heading(), self._describe("active"), key, *self._point(key),
                           self._course(key), self._cell(key, "length", "nm")))

    def _columns(self, p, row, data, role):
        ratios = (.2, .23, .24, .16, .17) if row.width() >= self._compact_width else (.33, 0, 0, .32, .35)
        x = row.x()
        for i, (text, ratio) in enumerate(zip(data, ratios)):
            if ratio:
                cell = QRectF(x, row.y(), row.width()*ratio-3, row.height())
                label(p, cell, text, role, "sm" if row.width() < 606 else "md",
                      align=Qt.AlignRight if i else Qt.AlignLeft, weight="medium")
                x += row.width()*ratio

    def _draw(self, p, area):
        super()._draw(p, area)
        if not self._index:
            return
        gap = T("layout.inline.gap")*2
        head = QRectF(gap, self._head_height-30, area.width()-gap*2, 28)
        p.fillRect(head, ink("bg.base"))
        self._columns(p, head, (self._name("legs"), self._text("route_lat"), self._text("route_lon"),
                                self._text("route_course"), self._text("route_length")), "text.secondary")

    def _draw_row(self, p, row, key, selected):
        active = key == self._value("active", trusted=True)
        gap = T("layout.inline.gap")
        rect = row.adjusted(-gap, 0, gap, 0)
        p.fillRect(rect, ink("primary.subtle" if active else "bg.base"))
        if selected:
            p.fillRect(QRectF(rect.x(), rect.y()+2, 4, rect.height()-4), ink("instrument.selected"))
        self._columns(p, row, (key+(" →" if active else ""), *self._point(key), self._course(key),
                               self._cell(key, "length", "nm")), "instrument.actual" if active else "text.primary")

    def _draw_footer(self, p, box):
        text = self._name("active")+" "+self._format("active")
        if self._expanded:
            part = box.adjusted(0, 0, 0, -box.height()/2)
            label(p, part, self._selected+"   "+"  ".join(self._point(self._selected)), "instrument.selected", "sm")
            label(p, part.translated(0, part.height()), self._heading(), "text.secondary", "sm")
        else:
            label(p, box, text, "instrument.actual", "sm", weight="semibold")


class WheelOverIndicator(DataInstrument):
    """相对入航方向的转舵线示意。距线量、过线结果及计划半径由宿主分别给出。"""

    turn_inspected = Signal(str, arguments=["waypoint"])
    _title = "M13"
    _fields = {"to_line": "nm", "remaining": "s", "radius": "m", "turn": "deg", "passed": "bool", "waypoint": "str"}
    _defaults = {"show_tangent": True, "unit": "NM"}
    _choices = {"unit": ("NM", "m")}
    _minimum = (248, 204)
    _preferred = (602, 300)

    def _format(self, field):
        value = self._value(field)
        if field == "remaining":
            passed = self._value("passed", trusted=True)
            if passed is True:
                return self._text("wol_passed")
            if passed is None:
                return self._text("blank")
            if value is not None:
                if value < 0:
                    return self._text("invalid")
                mins, seconds = divmod(round(value), 60)
                return f"{mins:02d}:{seconds:02d}"
        if value is not None and field == "to_line":
            unit = self._config["unit"]
            return f"{value*(1852 if unit == 'm' else 1):.6g} "+self._text("unit."+unit)
        return super()._format(field)

    def _inspect(self):
        waypoint = self._value("waypoint", trusted=True)
        self._details = not self._details
        self.update()
        if waypoint and self._details:
            self.turn_inspected.emit(waypoint)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if not event.isAutoRepeat():
                self._inspect()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._inspect()
            return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        gap = T("layout.gutter")
        face, cells, wide = split(area.adjusted(gap, gap, -gap, -gap), 3)
        turn, radius, passed = (self._value(k, trusted=True) for k in ("turn", "radius", "passed"))
        readout(self, p, cells[0], "to_line", role="instrument.actual", wide=wide)
        if passed and self.quality("remaining") != "valid":
            label(p, cells[1], self._text("wol_passed"), "instrument.draft", weight="medium")
        else:
            readout(self, p, cells[1], "remaining", role="instrument.draft", wide=wide)
        caption = self._text("turn_left" if turn < 0 else "turn_right") if turn else self._name("turn")
        readout(self, p, cells[2], "turn", wide=wide, caption=caption)
        p.fillRect(face, ink("bg.muted"))
        if not wide or turn is None or not 0 < abs(turn) < 180 or not radius or radius < 0:
            state = self._text("blank" if passed is None else "wol_passed" if passed else "wol_approach")
            label(p, face, self._format("waypoint")+"  ·  "+state, weight="medium")
            return
        with clipped(p, face):
            right = turn > 0
            side = 1 if right else -1
            size = min(face.width(), face.height())
            r = min(size*.37, size*.48/tan(radians(abs(turn)/2)))
            line = QPointF(face.center().x()-side*size*.19, face.top()+face.height()*.6)
            center = line+QPointF(side*r, 0)
            bearing = -side*90
            point = line-QPointF(0, r*tan(radians(abs(turn)/2)))
            end = polar(center, r, bearing+turn)
            if self._config["show_tangent"]:
                p.setPen(pen("instrument.grid", 1.5, True))
                p.drawLine(line, point)
                p.drawLine(point, end)
                p.setBrush(ink("bg.base"))
                p.drawEllipse(point, 4, 4)
            p.setPen(pen("instrument.actual", 2.5))
            p.drawLine(line, QPointF(line.x(), face.bottom()))
            p.drawLine(end, polar(end, size*.8, turn))
            arc(p, center, r, bearing, turn, "instrument.actual", 2.5)
            p.setPen(pen("instrument.grid", 1.5))
            p.drawLine(center, end)
            p.setPen(pen("instrument.draft", 2))
            p.drawLine(line-QPointF(size*.21, 0), line+QPointF(size*.21, 0))
            label(p, QRectF(line.x()-side*size*.2-44, line.y()-26, 88, 22),
                  self._text("wol"), "instrument.draft", "sm")
            label(p, QRectF(center.x()-46, center.y()+8, 92, 24), self._format("radius"), weight="medium")
            label(p, QRectF(point.x()-58, point.y()-26, 116, 22), self._format("waypoint"), "text.secondary")
            if passed is not None and self._value("to_line", trusted=True) is not None:
                distance = abs(self._value("to_line"))*1852/radius
                if passed:
                    angle = side*min(abs(turn), degrees(distance))
                    vessel(p, polar(center, r, bearing+angle), size*.075, angle)
                else:
                    vessel(p, line+QPointF(0, min(size*.29, distance*r)), size*.075)


class AnchorWatchPlot(DataInstrument):
    """按锚位投影轨迹并检查历史点。断流时只保留同源、同锚位的一条最后有效记录。"""

    sample_selected = Signal(int, arguments=["index"])
    _title = "M15"
    _fields = {"anchor": "point", "radius": "m", "track": "record[]", "outside": "bool?"}
    _defaults = {"north_up": True, "trail_minutes": 30, "up_deg": 0, "zoom": 1.}
    _limits = {"trail_minutes": (.01, 10080), "up_deg": (-360, 360), "zoom": (.125, 12)}
    _minimum = (254, 232)
    _preferred = (604, 332)

    def __init__(self, parent=None, *, clock=None):
        self._anchor_key = self._last = self._picked = None
        self._samples = ()
        self._lost = True
        super().__init__(parent, clock=clock)

    def _configured(self, previous):
        if previous["trail_minutes"] != self._config["trail_minutes"]:
            self._changed(self.data())
        self._accessible()

    def _changed(self, previous):
        point = self._value("anchor", trusted=True)
        frame = self.data()
        source = self._channels.readings["track"]
        key = (point, frame.meta.source, frame.meta.session, source.source, source.session) if frame else None
        if key != self._anchor_key or point is None:
            self._anchor_key = key
            self._last = self._picked = None
        self._lost = True
        self._samples = ()
        if point is None:
            return
        rows = sequence(self._value("track", trusted=True))
        now = self._now()
        valid = []
        last_time = frame.meta.sampled_at
        observed = None
        for i, row in enumerate(rows):
            if not isinstance(row, Mapping):
                continue
            moment, _ = member(row.get("at"), "datetime", now, trusted=True)
            if moment is None:
                continue
            if observed is None or moment > observed:
                observed = moment
            if last_time is None or moment > last_time:
                last_time = moment
            position, _ = member(row.get("pos"), "point", now, trusted=True)
            if position is None:
                continue
            offset = east_north(point, position)
            if offset is not None:
                valid.append((i, moment, offset))
        valid.sort(key=lambda item: item[1])
        if valid:
            latest = valid[-1]
            if not self._last or latest[1] >= self._last[1]:
                self._last = latest
                self._lost = latest[1] != observed or not isinstance(rows[-1], Mapping) or rows[-1].get("at") is None
            self._samples = tuple(item for item in valid if
                                  (last_time-item[1]).total_seconds() <= 60*self._config["trail_minutes"])
            if not self._samples:
                self._lost = True
        if self._picked is not None and not any(row[1] == self._picked for row in self._samples):
            self._picked = None

    def _current(self):
        if self._picked is not None:
            return next((s for s in self._samples if s[1] == self._picked), self._last)
        return self._last

    def selected_index(self) -> int | None:
        """返回当前帧中选中的原始轨迹下标，断流时不返回上一帧的历史下标。"""
        sample = self._current()
        if sample is None or self._lost and self._picked is None:
            return None
        return sample[0]

    def _select(self, row):
        moment = row[1] if row else None
        if self._picked != moment:
            self._picked = moment
            self._accessible()
            self.update()
            index = self.selected_index()
            if index is not None:
                self.sample_selected.emit(index)

    def _status(self):
        if self._picked is not None:
            return self._text("anchor_history")
        if self._lost:
            return self._text("anchor_last" if self._last else "no_position")
        state = self._value("outside", trusted=True)
        return self._text(self.quality("outside") if state is None else "anchor_outside" if state else "anchor_inside")

    def _distance(self):
        row = self._current()
        return f"{hypot(*row[2]):.1f} "+self._unit("radius") if row else self._text("blank")

    def _stamp(self):
        row = self._current()
        return row[1].isoformat(timespec="seconds") if row else self._text("blank")

    def _summary(self):
        return " · ".join((self._text("anchor_distance")+" "+self._distance(),
                           self._describe("radius"), self._status(), self._stamp()))

    def _layout(self):
        gap = T("layout.gutter")
        return split(QRectF(self.rect()).adjusted(gap, gap, -gap, -gap), 3, side=170)

    def _project(self, offset):
        face = self._layout()[0]
        span = self._value("radius", trusted=True)
        if not span or span < 1.e-6 or not self._value("anchor", trusted=True):
            return None
        angle = radians(0 if self._config["north_up"] else self._config["up_deg"])
        x, y = offset
        scale = min(face.width(), face.height())*.4*self._config["zoom"]/span
        return face.center()+QPointF(x*cos(angle)-y*sin(angle), -x*sin(angle)-y*cos(angle))*scale

    def _zoom(self, factor):
        self.set_config(zoom=max(.125, min(12., self._config["zoom"]*factor)))

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape and self._picked is not None:
            self._select(None)
        elif key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            self._zoom(.8 if key == Qt.Key_Minus else 1.25)
        elif self._samples and key in (Qt.Key_Left, Qt.Key_Right):
            i = next((i for i, s in enumerate(self._samples) if s[1] == self._picked), len(self._samples)-1)
            self._select(self._samples[(i+(-1 if key == Qt.Key_Left else 1))%len(self._samples)])
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event):
        if self.hasFocus() and event.angleDelta().y():
            self._zoom(1.25 if event.angleDelta().y() > 0 else .8)
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event):
        if (not self._details and event.button() == Qt.LeftButton and self._samples
                and self._layout()[0].contains(event.position()) and self._project((0, 0)) is not None):
            def distance(row):
                pt = self._project(row[2])-event.position()
                return hypot(pt.x(), pt.y())
            row = min(self._samples, key=distance)
            if distance(row) <= self._hit_size()/2:
                self._select(row)
            return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        face, cells, wide = self._layout()
        center = face.center()
        p.fillRect(face, ink("instrument.scope"))
        radius = min(face.width(), face.height())*.4*self._config["zoom"]
        if self._project((0., 0.)) is not None:
            with clipped(p, face):
                p.setPen(pen("instrument.draft", 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(center, radius))
                p.setPen(pen("instrument.grid"))
                p.drawEllipse(disc(center, radius*.5))
                p.setPen(pen("text.primary", 2))
                p.drawEllipse(center, 4, 4)
                p.drawLine(center+QPointF(0, 4), center+QPointF(0, 16))
                arc(p, center+QPointF(0, 5), 11, 126, 108, "text.primary", 2)
                p.setPen(pen("instrument.actual", 2))
                prior = None
                for i, time, offset in self._samples:
                    pt = self._project(offset)
                    if prior and i == prior[0]+1:
                        p.drawLine(prior[1], pt)
                    p.drawEllipse(pt, 1, 1)
                    prior = i, pt
                row = self._current()
                if row:
                    pt = self._project(row[2])
                    p.setPen(pen("instrument.grid", 1, dashed=True))
                    p.drawLine(center, pt)
                    if self._lost or self._picked is not None:
                        p.setPen(pen("instrument.draft", 2))
                        p.drawEllipse(pt, 6, 6)
                    else:
                        vessel(p, pt, 10)
                angle = 0 if self._config["north_up"] else -self._config["up_deg"]
                north = face.topLeft()+QPointF(32, 32)
                marker(p, north, angle+180, -4, 4, role="text.primary")
                label(p, disc(polar(north, 18, angle), 10), self._text("north"), "text.primary", "sm")
        else:
            label(p, face, self._text("invalid" if self.data() else "empty"))
        readout(self, p, cells[1], "radius", wide=wide)
        for cell, caption, text in ((cells[0], self._text("anchor_distance"), self._distance()),
                                    (cells[2], self._name("outside"), self._status())):
            top = QRectF(cell.x(), cell.center().y()-23, cell.width(), 20)
            label(p, top, caption, "text.secondary", "sm")
            label(p, top.translated(0, 23), text, "instrument.actual" if not self._lost else "instrument.draft",
                  "title.sm" if wide else "sm", weight="medium")
        if self._current() and wide:
            label(p, QRectF(face.left()+6, face.bottom()-28, face.width()-12, 24), self._stamp(),
                  "text.secondary", "sm")


class DockingVelocity(AxisSelection, DataInstrument):
    """船体坐标下的纵向及两个独立横移速度。选中测点不改变速度基准。"""

    station_selected = Signal(str, arguments=["station"])
    _title = "M17"
    _fields = {"surge": "cm_s", "bow": "cm_s?", "stern": "cm_s?", "reference": "str"}
    _axes = ("surge", "bow", "stern")
    _defaults = {"positive": "ahead_starboard", "vector_scale": 3}
    _choices = {"positive": ("ahead_starboard", "ahead_port", "astern_starboard", "astern_port")}
    _limits = {"vector_scale": (.001, 1.e4)}
    _preferred = (600, 316)
    _minimum = (268, 213)

    def _selected_changed(self, key):
        self.station_selected.emit(key)

    def _configured(self, previous):
        self._accessible()

    def _velocity(self, key):
        value = self._value(key, trusted=True)
        ref = self._value("reference", trusted=True)
        own = self._channels.readings[key].reference
        if not ref or value is None or own and ref != own:
            return None
        normal = "ahead" if key == "surge" else "starboard"
        return value if normal in self._config["positive"] else -value

    def _direction(self, key):
        value = self._velocity(key)
        if value is None:
            return self._text("ref_mismatch" if self.quality(key) == "valid" else self.quality(key))
        if value == 0:
            return self._text("still")
        if key == "surge":
            return self._text("ahead" if value > 0 else "astern")
        return self._text("starboard_side" if value > 0 else "port_side")

    def _summary(self):
        return " · ".join((self._describe(self._selected), self._direction(self._selected),
                           self._describe("reference"), super()._summary()))

    def _face(self):
        gap = T("layout.gutter")
        return split(QRectF(self.rect()).adjusted(gap, gap, -gap, -gap), 3, side=206, breakpoint=452)

    def _rows(self):
        face, cells, wide = self._face()
        if wide:
            return dict(zip(self._axes, cells))
        h = (self.height()-42)/3
        return {key: QRectF(6, 36+i*h, self.width()-12, h) for i, key in enumerate(self._axes)}

    def _inspect(self, point):
        face, cells, wide = self._face()
        if wide and face.contains(point) and not self._details:
            x, y = point.x()-face.center().x(), point.y()-face.center().y()
            self._select("surge" if abs(x) < face.width()*.12 else "bow" if y < 0 else "stern")
        else:
            super()._inspect(point)

    def _draw(self, p, area):
        face, cells, wide = self._face()
        if wide:
            p.fillRect(face, ink("instrument.scope"))
            center = face.center()
            r = min(face.width(), face.height())*.32
            vessel(p, center, r)
            for key in self._axes:
                value = self._velocity(key)
                if not value:
                    continue
                straight = key == "surge"
                start = center if straight else center+QPointF(0, r*(-.55 if key == "bow" else .66))
                angle = (0 if value > 0 else 180) if straight else (90 if value > 0 else 270)
                gap = r*.68 if straight else r*.34
                maximum = (face.height() if straight else face.width())/2-12
                length = min(maximum, gap+max(9, abs(value)*self._config["vector_scale"]))
                color = "instrument.actual" if key == self._selected else "instrument.selected"
                vector(p, start, gap, length, angle, r, color)
        top = QRectF(face.left()+6, face.top()+2, face.width()*.38 if wide else face.width(), 22)
        reference = self._value("reference")
        text = self._text("wind_"+reference) if reference in ("ground", "water") else self._format("reference")
        label(p, top, text, "text.secondary", "sm", align=Qt.AlignLeft)
        for key, box in self._rows().items():
            caption = self._name(key)+" · "+self._direction(key)
            selected = self._selected == key
            readout(self, p, box, key, caption=caption, wide=wide, selected=selected,
                    role="instrument.actual" if selected else "text.primary")


class TunnelThruster(RecordRows, DataInstrument):
    """同一双向量尺上的推力反馈与指令。选中操作仅改变浏览行。"""

    unit_selected = Signal(str, arguments=["unit_id"])
    _title = "M19"
    _fields = {"units": "record[]"}
    _defaults = {"positive": "starboard", "show_order": True}
    _choices = {"positive": ("starboard", "port")}
    _id_column = "units"
    _selection_signal = "unit_selected"
    _preferred = (636, 250)
    _row_height = 64
    _compact_width = 460

    def _heading(self):
        return self._name("units")+"    ·    "+self._text("port_side")+"   0   "+self._text("starboard_side")

    def _state(self, key):
        state = self._row_text(key, "state")
        meanings = {"READY": "thruster_ready", "STOPPED": "thruster_stopped", "FAULT": "thruster_fault"}
        return self._text(meanings[state]) if state in meanings else state

    def _signed(self, key, field):
        value, quality = self._at(key, field, "pct")
        if quality != "valid":
            return None
        return value if self._config["positive"] == "starboard" else -value

    def _number(self, key, field):
        n = self._signed(key, field)
        if n is None:
            return self._text(self._at(key, field, "pct")[1])
        side = self._text("starboard_side" if n > 0 else "port_side") if n else ""
        return (side+" "+f"{abs(n):g}"+self._text("unit.%", "%")).strip()

    def _summary(self):
        key = self._selected
        if key is None:
            return super()._summary()
        parts = [key, self._state(key), self._text("measured")+" "+self._number(key, "actual")]
        if self._config["show_order"]:
            parts.append(self._text("ordered")+" "+self._number(key, "ordered"))
        return "   ·   ".join(parts)

    def _draw_row(self, p, row, key, selected):
        wide = row.width() >= self._compact_width
        title = QRectF(row.x(), row.y(), row.width()*.28, row.height()/2)
        label(p, title, key, align=Qt.AlignLeft, weight="semibold")
        label(p, title.translated(0, title.height()), self._state(key), "text.secondary", "sm", align=Qt.AlignLeft)
        show = self._config["show_order"]
        if wide:
            width = row.width()*.72-162
            x, y = row.x()+row.width()*.28, row.center().y()
            middle = x+width/2
            p.fillRect(QRectF(x, y-6, width, 12), ink("border.strong"))
            actual, order = (self._signed(key, field) for field in ("actual", "ordered"))
            if actual is not None:
                length = max(-1., min(1., actual/100))*width/2
                p.fillRect(QRectF(min(middle, middle+length), y-6, abs(length), 12), ink("instrument.actual"))
            p.setPen(pen("text.primary", 1.5))
            p.drawLine(QPointF(middle, y-13), QPointF(middle, y+13))
            if show and order is not None:
                point = QPointF(middle+max(-1., min(1., order/100))*width/2, y-8)
                marker(p, point, 180, 0, 8, hollow=True)
        right = row.adjusted(max(row.width()*.3, row.width()-154), 0, 0, 0)
        if show:
            right.setHeight(right.height()/2)
        label(p, right, self._text("measured")+"  "+self._number(key, "actual"),
              "instrument.actual", align=Qt.AlignRight, weight="medium")
        if show:
            label(p, right.translated(0, right.height()), self._text("ordered")+"  "+self._number(key, "ordered"),
                  "instrument.selected", align=Qt.AlignRight, weight="medium")


class EngineOrderTelegraph(AxisSelection, DataInstrument):
    """车令和回令的两条历史读数。选择只显示详情，不发送控制事件。"""

    entry_inspected = Signal(str, arguments=["side"])
    _title = "M22"
    _fields = {"station": "str", "order": "str", "ordered_at": "datetime", "reply": "str?", "replied_at": "datetime?"}
    _defaults = {"steps": (), "time_zone": "UTC"}
    _axes = ("order", "reply")
    _preferred = (612, 292)
    _minimum = (260, 212)

    def _validate_config(self, candidate):
        steps = candidate["steps"]
        if (not isinstance(steps, tuple) or len(steps) > 32 or not all(isinstance(k, str) and k for k in steps)
                or len(steps) != len(set(steps))):
            raise ValueError("请提供互不重复的车钟档位名，至多 32 档")
        _zone(candidate["time_zone"])

    def _configured(self, previous):
        self._accessible()

    def _selected_changed(self, key):
        self.entry_inspected.emit(key)

    def _rows(self):
        steps = self._config["steps"]
        if not steps or self.width() < 474 or len(steps)*28 > self.height()-56:
            return super()._rows()
        w = self.width()*.34
        return {"order": QRectF(6, 6, w-6, self.height()-62),
                "reply": QRectF(self.width()-w, 6, w-6, self.height()-62)}

    def mousePressEvent(self, event):
        if (event.button() == Qt.LeftButton and not self._details
                and self._rows()[self._selected].contains(event.position())):
            self.entry_inspected.emit(self._selected)
            return
        super().mousePressEvent(event)

    def _format(self, field):
        if field in ("ordered_at", "replied_at") and self._value(field):
            return self._value(field).astimezone(_zone(self._config["time_zone"])).strftime("%H:%M:%S %Z")
        return super()._format(field)

    def _result(self):
        order, issued, reply, received = (self._value(k, trusted=True) for k in
                                         ("order", "ordered_at", "reply", "replied_at"))
        if not order or not issued:
            return self._text("missing")
        if not reply or received is None or received < issued:
            return self._text("order_waiting")
        return self._text("order_match" if reply == order else "order_differ")

    def _summary(self):
        return " · ".join((self._describe("station"), self._name(self._selected),
                           self._result(), super()._summary()))

    def _draw(self, p, area):
        boxes = self._rows()
        wide = boxes["order"].x() != boxes["reply"].x()
        steps = self._config["steps"]
        if wide:
            column = QRectF(area.width()*.37, 8, area.width()*.26, self.height()-66)
            h = column.height()/len(steps)
            for i, name in enumerate(steps):
                rect = QRectF(column.x(), column.y()+i*h+2, column.width(), h-4)
                p.setPen(pen("border"))
                p.setBrush(ink("bg.muted"))
                p.drawRoundedRect(rect, T("radius.sm"), T("radius.sm"))
                label(p, rect, self._text("step."+name, name), weight="medium")
                for key, side, role in (("order", -1, "instrument.selected"), ("reply", 1, "instrument.actual")):
                    if self._value(key, trusted=True) == name:
                        start = rect.center()+QPointF(side*rect.width()/2, 0)
                        marker(p, start, 90 if side > 0 else 270, 0, 6, role=role)
        for key, box in boxes.items():
            role = "instrument.selected" if key == "order" else "instrument.actual"
            if key == self._selected:
                p.fillRect(box, ink("primary.subtle"))
            stamp = "ordered_at" if key == "order" else "replied_at"
            center = box.center()
            h = min(40, box.height()/3)
            top = QRectF(box.x(), center.y()-h*1.5, box.width(), h)
            label(p, top, self._name(key), "text.secondary", "sm")
            label(p, top.translated(0, h), self._format(key), role,
                  "title.lg" if wide else "title.sm", weight="semibold")
            label(p, top.translated(0, 2*h), self._format(stamp), "text.secondary", "sm")
        label(p, QRectF(4, self.height()-(50 if wide else 34), self.width()-8, 32),
              self._format("station")+"  ·  "+self._result(), "instrument.draft", weight="medium")


class MarineEngineVitals(RecordRows, PanelInstrument):
    """各自带单位、量程和来源的机舱读数。切换主机后不沿用旧检查项。"""

    channel_selected = Signal(str, arguments=["name"])
    _title = "M26"
    _fields = {"engine_id": "str", "channels": "record[]"}
    _defaults = {"show_bounds": True, "show_units": True}
    _id_column = "channels"
    _record_key = "name"
    _selection_signal = "channel_selected"
    _preferred = (660, 298)
    _row_height = 60

    def _changed(self, previous):
        engine = self._value("engine_id", trusted=True)
        if engine != getattr(self, "_engine", None):
            self._selected = None
            self._expanded = False
        self._engine = engine
        super()._changed(previous)

    def _heading(self):
        return self._format("engine_id")+"  ·  "+self._name("channels")

    def _reading(self, key):
        value, status = self._at(key, "value", "float")
        unit, state = self._at(key, "unit", "str")
        low, high = (self._at(key, field, "float") for field in ("low", "high"))
        bounds = ((low[0], high[0]) if low[1] == high[1] == "valid" and low[0] < high[0] else None)
        raw = self._entry(key).get("value")
        if not self._value("engine_id", trusted=True) or not unit or state != "valid" or (
                getattr(raw, "unit", "") and raw.unit != unit):
            return None, self._text("invalid"), None
        if value is None:
            return None, self._text(status), bounds
        text = f"{value:g}"+(" "+unit if self._config["show_units"] else "")
        if status != "valid":
            return None, text+" "+self._text(status), bounds
        if bounds and not bounds[0] <= value <= bounds[1]:
            text += " "+self._text("above" if value > bounds[1] else "below")
        return value, text, bounds

    def _summary(self):
        key = self._selected
        if not key:
            return super()._summary()
        value, text, bounds = self._reading(key)
        source = getattr(self._entry(key).get("value"), "source", "") or self._format("engine_id")
        parts = [source, key, text]
        if self._config["show_bounds"]:
            parts.append(self._text("work_interval")+" "+(
                f"{bounds[0]:g}–{bounds[1]:g}" if bounds else self._text("invalid")))
        return " · ".join(parts)

    def _draw_row(self, p, row, key, selected):
        value, text, bounds = self._reading(key)
        wide = row.width() >= 422
        top = row if wide else row.adjusted(0, 0, 0, -row.height()/2)
        label(p, top.adjusted(0, 0, -row.width()*(.72 if wide else .57), 0), key, align=Qt.AlignLeft,
              weight="semibold", scale="md" if wide else "sm")
        role = ("instrument.draft" if value is not None and bounds and not bounds[0] <= value <= bounds[1]
                else "instrument.actual")
        label(p, top.adjusted(row.width()*(.68 if wide else .44), 0, 0, 0), text, role, align=Qt.AlignRight,
              weight="semibold", scale="md" if wide else "sm")
        if not bounds:
            if wide:
                label(p, row, self._text("uncalibrated"), "text.secondary", "sm")
            return
        x = row.left()+row.width()*.27 if wide else row.left()+14
        w = row.width()*.4 if wide else row.width()-28
        bar = QRectF(x, row.center().y()+(-7 if wide else 13), w, 6)
        low, high = bounds
        margin = (high-low)*.5
        show = self._config["show_bounds"]
        rail(p, bar, value, low-margin, high+margin,
             bands=(dict(low=low, high=high, role="success"),) if show else (), role=role)
        if show and wide:
            for i, end in enumerate(bounds):
                label(p, QRectF(x+w*(.25+.5*i)-28, bar.bottom()+3, 56, 20), f"{end:g}", "text.secondary", "sm")

    def _draw_footer(self, p, box):
        if self._expanded:
            value = self._entry(self._selected).get("value")
            detail = getattr(value, "reason", "") or self._row_text(self._selected, "unit")
            label(p, box, self._summary()+"  ·  "+detail, "text.primary", "sm")
        else:
            super()._draw_footer(p, box)


class TankLevelBank(RecordRows, DataInstrument):
    """有标定容积才绘制占比，严禁用液面高度推断非规则舱体存量。"""

    tank_selected = Signal(str, arguments=["tank_id"])
    _title = "M29"
    _fields = {"tanks": "record[]"}
    _id_column = "tanks"
    _selection_signal = "tank_selected"
    _defaults = {"group_by": "fluid", "show_level": True}
    _choices = {"group_by": ("fluid", "source")}
    _preferred = (692, 320)
    _foot_height = 58
    _row_height = 58

    def _ordered(self):
        return tuple(sorted(self._index, key=lambda k: self._row_text(k, self._config["group_by"])))

    def _numbers(self, key):
        def measure(name, kind):
            number, state = self._at(key, name, kind)
            return number if state == "valid" and number >= 0 else None
        cap = measure("capacity", "m3") or None
        volume = measure("volume", "m3")
        level = measure("level", "m")
        fraction = volume/cap if volume is not None and cap and volume <= cap else None
        return level, volume, cap, fraction

    def _total(self, key):
        fluid, quality = self._at(key, "fluid", "str")
        if not fluid or quality != "valid" or len(self._index) != len(sequence(self._value("tanks"))):
            return None
        total = 0.
        for other in self._index:
            group, quality = self._at(other, "fluid", "str")
            if not group or quality != "valid":
                return None
            if group == fluid:
                level, volume, cap, fraction = self._numbers(other)
                if fraction is None:
                    return None
                total += volume
        return total

    def _volumes(self, key):
        _, volume, cap, fraction = self._numbers(key)
        number = lambda v: f"{v:g}" if v is not None else self._text("blank")
        text = number(volume)+" / "+number(cap)+" "+self._text("unit.volume", "m³")
        if volume is not None and fraction is None:
            text += " "+self._text("invalid")
        return text

    def _level(self, key):
        if not self._config["show_level"]:
            return ""
        level = self._numbers(key)[0]
        return f"{level:g} "+self._text("unit.level", "m") if level is not None else self._text("missing")

    def _lines(self):
        key = self._selected
        total = self._total(key)
        amount = self._text("tank_incomplete") if total is None else f"{total:g} "+self._text("unit.volume", "m³")
        return (" · ".join(filter(None, (key, self._row_text(key, "source"), self._volumes(key), self._level(key)))),
                " · ".join((self._row_text(key, "fluid"), self._text("tank_sum"), amount)))

    def _summary(self):
        return " · ".join(self._lines()) if self._selected else super()._summary()

    def _boxes(self):
        if self.width() < 510 or self.height() < 253 or not self._index:
            return super()._boxes()
        keys = self._ordered()
        gap = T("layout.inline.gap")
        n = min(len(keys), int(self.width()//144))
        start = min(len(keys)-n, keys.index(self._selected)//n*n)
        w = (self.width()-gap)/n
        return {key: QRectF(gap+i*w, self._head_height, w-gap, self.height()-self._head_height-self._foot_height)
                for i, key in enumerate(keys[start:start+n])}

    def _draw_row(self, p, row, key, selected):
        group = self._row_text(key, self._config["group_by"])
        fraction = self._numbers(key)[3]
        ratio = f"{fraction:.0%}" if fraction is not None else self._text("blank")
        role = "instrument.actual" if selected else "instrument.selected"
        top = QRectF(row.x(), row.y(), row.width(), 26)
        if self.width() < 510 or self.height() < 253:
            label(p, top.adjusted(0, 0, -76, 0), group+"  ·  "+key, align=Qt.AlignLeft, weight="medium")
            label(p, top, self._level(key), "text.secondary", "sm", align=Qt.AlignRight)
            bar = QRectF(row.x(), top.bottom()+8, row.width()-58, 8)
            p.fillRect(bar, ink("instrument.grid", .45))
            if fraction is not None:
                bar.setWidth(bar.width()*fraction)
                p.fillRect(bar, ink(role))
            label(p, top.translated(0, 25), ratio, role, "sm", align=Qt.AlignRight)
            return
        label(p, top, group, role, weight="semibold")
        body = row.adjusted(0, 30, 0, -50)
        rect = QRectF(body.x()+body.width()*.06, body.y(), body.width()*.46, body.height())
        tank(p, rect, fraction, role)
        side = body.adjusted(body.width()*.56, 0, 0, 0)
        label(p, side.translated(0, -10), ratio, role, weight="semibold")
        label(p, side.translated(0, 11), self._level(key), "text.secondary", "sm")
        label(p, top.translated(0, row.height()-50), key, weight="semibold")
        label(p, top.translated(0, row.height()-28), self._volumes(key), "text.secondary", "sm")

    def _draw_footer(self, p, box):
        for i, text in enumerate(self._lines()):
            line = QRectF(box.x(), box.y()+i*box.height()/2, box.width(), box.height()/2)
            label(p, line, text, "text.secondary" if i else "text.primary", "sm")


class MarineInclinometer(AxisSelection, DataInstrument):
    """从船尾观察的横摇，正号可选。峰值为两个独立的无符号舷侧幅值。"""

    peak_selected = Signal(str, arguments=["side"])
    _title = "M32"
    _fields = {"heel": "deg", "port_peak": "deg", "starboard_peak": "deg", "period": "s?", "window": "s"}
    _axes = ("port", "starboard")
    _defaults = {"positive": "starboard", "span": 30}
    _choices = {"positive": _axes}
    _limits = {"span": (1, 90)}
    _preferred = (566, 308)
    _minimum = (246, 232)

    def _selected_changed(self, key):
        self.peak_selected.emit(key)

    def _heel(self):
        angle = self._value("heel", trusted=True)
        if angle is not None and abs(angle) <= 180:
            return angle if self._config["positive"] == "starboard" else -angle

    def _caption(self):
        angle = self._heel()
        if angle is None:
            return self._name("heel")
        if angle == 0:
            return self._text("upright_hull")
        return self._text("port_side" if angle < 0 else "starboard_side")+" · "+self._name("heel")

    def _format(self, field):
        value = self._value(field)
        if value is not None:
            if field in ("period", "window") and value <= 0:
                return self._text("invalid")
            if field == "heel" or field.endswith("_peak"):
                if abs(value) > 180 or (field != "heel" and value < 0):
                    return self._text("invalid")
                return f"{abs(value):g}"+self._unit(field)+(" ↑" if abs(value) > self._config["span"] else "")
        return super()._format(field)

    def _summary(self):
        return " · ".join((self._caption(), self._format("heel"), self._describe("period"),
                           self._describe(self._selected+"_peak"), self._describe("window")))

    def _layout(self):
        face, cells, wide = split(QRectF(self.rect()), 3, side=184, breakpoint=438)
        h = self._hit_size()
        center = QPointF(face.center().x(), face.y()+(face.height()-h)*.76)
        radius = min(face.width()*.48, center.y()-face.y()-16)
        return face, cells, wide, center, radius

    def _rows(self):
        face = self._layout()[0]
        h = self._hit_size()
        return {key: QRectF(face.x()+i*face.width()/2, face.bottom()-h, face.width()/2, h)
                for i, key in enumerate(self._axes)}

    def _sweep(self, value):
        return min(1., max(-1., value/self._config["span"]))*74

    def _peaks(self):
        for i, key in enumerate(self._axes):
            value = self._value(key+"_peak", trusted=True)
            if value is not None and 0 <= value <= 180:
                yield key, self._sweep(value if i else -value)

    def mousePressEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton:
            _, _, _, center, radius = self._layout()
            hits = [(hypot(d.x(), d.y()), key) for key, a in self._peaks()
                    for d in [event.position()-polar(center, radius+7, a)]]
            if hits and min(hits)[0] < self._hit_size()/2:
                self._select(min(hits)[1])
                return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        face, cells, wide, center, r = self._layout()
        arc(p, center, r, -74, 148)
        ticks(p, center, r, -74, 148, 30, 5, length=9, minor=r >= 80)
        for i in range(-3, 4, 1 if r > 110 else 3):
            value = self._config["span"]*i/3
            label(p, disc(polar(center, r-21, self._sweep(value)), 17), f"{abs(value):.3g}", "text.secondary", "sm")
        peaks = dict(self._peaks())
        if len(peaks) == 2:
            arc(p, center, r+6, peaks["port"], peaks["starboard"]-peaks["port"], "instrument.selected", 3)
        for key, angle in peaks.items():
            marker(p, center, angle, r+2, 6 if key == self._selected else 4, hollow=True)
        heel = self._heel()
        if heel is not None:
            p.setPen(pen("instrument.actual", 3))
            theta = self._sweep(heel)
            p.drawLine(polar(center, r*.36, theta), polar(center, r-2, theta))
            p.save()
            p.translate(center)
            p.rotate(heel)
            u = min(r*.51, (face.height()-self._hit_size())*.215)
            p.setPen(pen("text.primary", 2))
            p.setBrush(ink("bg.muted"))
            p.drawRect(QRectF(-u*.45, -u*.55, u*.9, u*.54))
            p.setBrush(ink("instrument.actual", .36))
            p.drawPolygon(QPolygonF([QPointF(x*u,y*u) for x,y in
                                    ((-1,-.16),(1,-.16),(.64,.43),(-.64,.43))]))
            p.restore()
        p.setPen(pen("instrument.grid", 1.5, True))
        p.drawLine(center-QPointF(r*.86,0), center+QPointF(r*.86,0))
        for key, row in self._rows().items():
            field = key+"_peak"
            if key == self._selected:
                p.fillRect(row.adjusted(4, 1, -4, -2), ink("primary.subtle"))
            label(p, row, self._name(field)+" "+self._format(field), "instrument.selected", "sm",
                  weight="semibold" if key == self._selected else "regular")
        readout(self, p, cells[0], "heel", caption=self._caption(), role="instrument.actual", wide=wide)
        readout(self, p, cells[1], "period", wide=wide)
        readout(self, p, cells[2], "window", wide=wide)


class SailingVmg(DataInstrument):
    """沿所选目标轴投影。向标和向风各用一整条输入，不跨目标拼接数据。"""

    vmg_mode_changed = Signal(str, arguments=["kind"])
    _title = "M36"
    _fields = {"modes": "record[]"}
    _defaults = {"kind": "waypoint", "show_projection": True}
    _kinds = ("waypoint", "wind")
    _choices = {"kind": _kinds}
    _preferred = (568, 324)
    _minimum = (264, 232)

    def _mode(self, kind):
        def field(row, name, unit):
            return member(row.get(name), unit, self._now(), trusted=True)[0]

        rows = [row for row in sequence(self._value("modes", trusted=True))
                if isinstance(row, Mapping) and field(row, "kind", "str") == kind]
        if len(rows) != 1:
            return None
        row = rows[0]
        target = field(row, "target", "str")
        if not target or not target.strip():
            return None
        return dict(target=target, speed=field(row, "speed", "kt"), vmg=field(row, "vmg", "kt"),
                    delta=field(row, "delta", "deg"), source=field(row, "source", "str"))

    def _tabs(self):
        width = self.width()/2
        return {k: QRectF(i*width+4, 4, width-8, self._hit_size()) for i, k in enumerate(self._kinds)}

    def _choose(self, kind):
        if self._mode(kind) is not None and kind != self._config["kind"]:
            self.set_config(kind=kind)
            self.vmg_mode_changed.emit(kind)

    def _configured(self, previous):
        self._accessible()

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Left, Qt.Key_Right):
            self._choose(self._kinds[int(self._config["kind"] == "waypoint")])
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton:
            for key, box in self._tabs().items():
                if box.contains(event.position()):
                    self._choose(key)
                    return
        super().mousePressEvent(event)

    def _values(self):
        mode = self._mode(self._config["kind"])
        missing = self._text("missing")
        if mode is None:
            return (missing,)*3
        v = mode["vmg"]
        return (missing if v is None else f"{v:+g} "+self._text("unit.vmg", "kt"),
                mode["target"], mode["source"] or missing)

    def _summary(self):
        return " · ".join((self._text("vmg_"+self._config["kind"]), *self._values()))

    def _draw(self, p, area):
        active = self._config["kind"]
        for key, tab in self._tabs().items():
            enabled = self._mode(key) is not None
            p.setBrush(ink("primary.subtle" if active == key else "bg.muted"))
            p.setPen(pen("instrument.selected" if key == active else "border", dashed=not enabled))
            p.drawRoundedRect(tab, T("radius.sm"), T("radius.sm"))
            text = self._text("vmg_"+key)+("" if enabled else " · "+self._text("missing"))
            label(p, tab, text, "text.primary" if enabled else "text.secondary", "sm", weight="medium")
        face, cells, wide = split(area.adjusted(4, self._hit_size()+10, -4, -4), 3, side=180)
        for i, (box, value, title) in enumerate(zip(cells, self._values(), ("vmg_"+active, "vmg_target", "source"))):
            readout(self, p, box, "modes", wide=wide, value=value, caption=self._text(title),
                    role="text.primary" if i else "instrument.actual")
        mode = self._mode(active)
        if not mode:
            label(p, face, self._text("missing"), "text.secondary")
            return
        speed, angle, vmg = mode["speed"], mode["delta"], mode["vmg"]
        if speed is None or angle is None or speed < 0:
            label(p, face, self._text("invalid"), "text.secondary")
            return
        angle = delta(angle, 0)
        show = self._config["show_projection"] and vmg is not None
        valid = not show or abs(speed*cos(radians(angle))-vmg) <= max(.1, speed*.01)
        line = QRectF(face.x(), face.y(), face.width(), 24)
        label(p, line, self._text("vmg_speed")+f"  {speed:g} "+self._text("unit.speed","kt")+
              f"    ·    {angle:+g}"+self._text("unit.delta","°"), "text.secondary", "sm")
        body = face.adjusted(20, 32, -20, -26)
        r = min(body.height()*.78, body.width()*.62)
        center = QPointF(body.center().x()-sin(radians(angle))*r*.32,
                         body.center().y()+cos(radians(angle))*r*.45)
        p.setPen(pen("instrument.grid", 1.5, True))
        p.drawLine(QPointF(center.x(), body.top()-4), QPointF(center.x(),body.bottom()+8))
        marker(p, QPointF(center.x(),body.top()-4), 180, 0, 4, role="instrument.selected")
        if speed > 0:
            vector(p, center, 0, r, angle, r, role="text.primary")
            if show and valid:
                endpoint = polar(center, r, angle)
                target = QPointF(center.x(), endpoint.y())
                p.setPen(pen("text.secondary", 1.5, True))
                p.drawLine(target, endpoint)
                if vmg:
                    vector(p, center, 0, r*abs(cos(radians(angle))), 0 if vmg > 0 else 180, r)
        vessel(p, center, min(19, r*.18), angle)
        if not valid:
            label(p, line.translated(0, face.height()-25), self._text("vmg_mismatch"), "instrument.draft", "sm")


class HeadingSourceMonitor(RecordRows, DataInstrument):
    """只比对同一基准、对时合格且质量有效的航向。查看来源不会改变主用罗经。"""

    source_inspected = Signal(str, arguments=["source_id"])
    _title = "M46"
    _fields = {"primary": "str", "sources": "record[]"}
    _defaults = {"span": 5, "max_skew_ms": 500}
    _limits = {"span": (.01, 180), "max_skew_ms": (0, 86400000)}
    _id_column = "sources"
    _selection_signal = "source_inspected"
    _preferred = (656, 334)
    _row_height = 52

    def _sample(self, key):
        def valid(field, kind):
            value, state = self._at(key, field, kind)
            return value if state == "valid" else None
        ref = valid("ref", "str")
        stamp = valid("at", "datetime")
        quality = valid("quality", "str")
        value = valid("heading", "deg")
        reference = getattr(self._entry(key).get("heading"), "reference", "")
        if quality != "valid" or not ref or (reference and ref != reference) or not stamp:
            value = None
        return value, ref, stamp, quality

    def _compare(self, key):
        primary = self._value("primary", trusted=True)
        current, ref, stamp, quality = self._sample(key)
        origin, other_ref, at, _ = self._sample(primary)
        if origin is None:
            return None, self._text("compass_unavailable")
        if current is None:
            return None, self._text(quality if quality in ("stale", "missing", "suspect") else "invalid")
        if ref != other_ref:
            return None, self._text("ref_mismatch")
        if abs((stamp-at).total_seconds())*1000 > self._config["max_skew_ms"]:
            return None, self._text("time_skew")
        value = delta(current, origin)
        text = self._text("compass_primary") if key == primary else f"{value:+.4g}"+self._text("unit.heading","°")
        return value, text

    def _heading(self):
        return self._title_text()+"  ·  "+self._name("primary")+" "+self._format("primary")

    def _summary(self):
        if not self._selected:
            return super()._summary()
        key = self._selected
        _, ref, stamp, quality = self._sample(key)
        at = stamp.isoformat(timespec="milliseconds") if stamp else self._text("missing")
        status = quality if quality in ("valid","suspect","invalid","stale","missing") else "invalid"
        return " · ".join((key, self._cell(key, "heading", "deg"), ref or self._text("blank"),
                           at, self._text(status), self._compare(key)[1]))

    def _draw_row(self, p, row, key, selected):
        wide = row.width() >= 452
        is_primary = key == self._value("primary", trusted=True)
        angle, ref, _, _ = self._sample(key)
        heading = (f"{angle%360:03g}"+self._text("unit.heading","°") if angle is not None
                   else self._cell(key, "heading", "deg"))
        value, text = self._compare(key)
        unit = "instrument.actual" if is_primary else "text.primary"
        top = row if wide else row.adjusted(0, 0, 0, -row.height()/2)
        label(p, top.adjusted(0, 0, -row.width()*(.79 if wide else .48), 0),
              ("◆ " if is_primary else "")+key, unit, align=Qt.AlignLeft, weight="semibold")
        label(p, top.adjusted(row.width()*(.22 if wide else .54), 0, -row.width()*.61 if wide else 0, 0),
              heading+" "+(ref or self._text("blank")), align=Qt.AlignLeft if wide else Qt.AlignRight)
        remaining = row.adjusted(row.width()*.4, 0, 0, 0) if wide else top.translated(0,top.height())
        if value is not None:
            x = remaining.x()+remaining.width()*.29
            y = remaining.center().y()
            half = remaining.width()*.27
            span = self._config["span"]
            dx = min(1.,max(-1.,value/span))*half
            p.setPen(pen("instrument.grid", 3))
            p.drawLine(QPointF(x-half,y), QPointF(x+half,y))
            p.fillRect(QRectF(x+min(0.,dx),y-5,abs(dx),10),
                       ink("instrument.actual" if value >= 0 else "instrument.selected"))
            p.setPen(pen("text.primary", 1))
            p.drawLine(QPointF(x,y-10), QPointF(x,y+10))
            if is_primary:
                marker(p, QPointF(x,y+5),0,0,5,hollow=True)
            if abs(value)>span:
                text += " ↑"
            remaining.adjust(remaining.width()*.58, 0, 0, 0)
        label(p, remaining, text, unit if value is not None else "instrument.draft",
              "md" if wide else "sm", align=Qt.AlignRight, weight="semibold")


class KeelClearanceProfile(SampleCurve, DataInstrument):
    """只展示外部沿程预测。缺测与位置断点独立保留，不用当前船底测深补齐。"""

    sample_selected = Signal(int, arguments=["index"])
    _title = "M14"
    _fields = {"profile": "record[]", "issued_at": "datetime"}
    _defaults = {"show_minimum": True, "time_zone": "UTC"}
    _track = True

    def _basis(self):
        return self._value("issued_at", trusted=True)

    def _samples(self):
        now = self._now()
        for i, row in enumerate(sequence(self._value("profile", trusted=True))):
            if not isinstance(row, Mapping):
                continue
            distance = member(row.get("along"), "nm", now, trusted=True)[0]
            if distance is not None and distance >= 0:
                height = member(row.get("clearance"), "m", now, trusted=True)[0]
                at = member(row.get("at"), "datetime", now, trusted=True)[0]
                yield i, (distance, height, True, at)

    def minimum_index(self) -> int | None:
        """净空最低处的原始下标，所有预测均缺测时为空。"""
        return min((i for i, row in self._points.items() if row[1] is not None),
                   key=lambda i: self._points[i][1], default=None)

    def _empty_text(self):
        state = self.quality("profile")
        return self._text("no_prediction" if state == "valid" else state)

    def _heading(self):
        return self._name("profile")+" · "+self._text("unit.m")+"    "+self._time(self._basis(), True)

    def _tick(self, row):
        return f"{row[0]:g}"

    def _sample_text(self):
        distance, height, _, at = self._points[self._selected]
        text = self._text("no_prediction") if height is None else f"{height:g} "+self._text("unit.m")
        return " · ".join((f"{distance:g} "+self._text("unit.NM"), text, self._time(at)))

    def _note(self):
        i = self.minimum_index()
        if not self._config["show_minimum"] or i is None:
            return self._text("keel_along")+" / "+self._text("unit.NM")
        distance, height, _, _ = self._points[i]
        return (self._text("keel_min")+f"  {height:g} "+self._text("unit.m")+
                f"  ·  {distance:g} "+self._text("unit.NM"))

    def _marks(self, p, box, position):
        i = self.minimum_index()
        if i is not None and self._config["show_minimum"]:
            point = position(i)
            p.setPen(pen("instrument.draft", 2, dashed=True))
            p.drawLine(point, QPointF(point.x(), box.bottom()))
            p.setBrush(ink("bg.base"))
            p.setPen(pen("instrument.draft", 3))
            p.drawEllipse(disc(point, 7))


class ManOverboardMarker(DataLayer):
    """只读位置记录。初始点和更新时间独立检查，不发送任何求救或设备操作命令。"""

    event_selected = Signal(str, arguments=["event_id"])
    _title = "M16"
    _hosts = ("R14",)
    _fields = {"event_id": "str", "initial": "point", "at": "datetime", "latest": "point?", "updated_at": "datetime?", "source": "str"}
    _defaults = {"show_link": True, "time_zone": "UTC"}

    def __init__(self):
        self._selected = None
        self._expanded = False
        self._identity = None
        super().__init__()

    def _validate_config(self, options):
        if not isinstance(options["time_zone"], str):
            raise ValueError("时区名必须为字符串")
        _zone(options["time_zone"])

    def _deselect(self):
        self._selected = None
        self._expanded = False

    def _changed(self):
        key = self._value("event_id"), self._value("at")
        if self._identity != key or self._selected not in self._records():
            self._deselect()
        self._identity = key

    def _records(self):
        if not self._value("event_id"):
            return {}
        result = {}
        first = self._value("at")
        for k, field in (("initial", "at"), ("latest", "updated_at")):
            point, at = self._value(k), self._value(field)
            if point is None or self._channels.readings[k].reference not in ("", "WGS84"):
                continue
            if k == "latest" and (at is None or first is None or at < first):
                continue
            result[k] = point, at
        return result

    def _points(self):
        host = self._host()
        if host is None or host.map_transform() is None:
            return {}
        return {k: pos for k, (point, at) in self._records().items() if (pos := host.project(point)) is not None}

    def _description(self, key, full=False):
        point, stamp = self._records()[key]
        when = stamp.astimezone(_zone(self._config["time_zone"])) if stamp else None
        time = when.strftime("%Y-%m-%d %H:%M:%S %Z" if full else "%H:%M:%S") if when else self._text("missing")
        name = self._text(key, self._text("M16."+key))
        if full:
            return " · ".join((name, time, " ".join(coordinates(self, point, "dd"))))
        return name+"  "+time

    def _summary(self):
        if not self._value("event_id"):
            return self._text("M16")+" · "+self._text(self.quality("event_id"))
        return " · ".join([self._value("event_id"), self._value("source") or self._text("unknown"),
                           *(self._description(k, True) for k in self._records()
                             if self._selected is None or k == self._selected)])

    def _choose(self, key):
        self._selected = key
        self._expanded = False
        event_id = self._value("event_id")
        self._update()
        self.event_selected.emit(event_id)

    def _input(self, event):
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape and self._selected is not None:
            self._deselect()
            self._update()
            return True
        pts = self._points()
        if not pts:
            return False
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            def distance(key):
                v = event.position()-pts[key]
                return hypot(v.x(), v.y())
            nearest = min(pts, key=distance)
            if distance(nearest) <= self._host()._hit_size()/2:
                self._choose(nearest)
                return True
            self._deselect()
            self._update()
        elif event.type() == QEvent.KeyPress:
            key = event.key()
            if key == Qt.Key_M and event.modifiers() == Qt.NoModifier:
                self._choose(next(iter(pts)))
                return True
            if self._selected in pts:
                if key in (Qt.Key_Left, Qt.Key_Up, Qt.Key_Down, Qt.Key_Right):
                    step = 1 if key in (Qt.Key_Down, Qt.Key_Right) else -1
                    keys = tuple(pts)
                    self._choose(keys[(keys.index(self._selected)+step)%len(keys)])
                elif key in (Qt.Key_Return, Qt.Key_Enter):
                    self._expanded = not self._expanded
                    self._update()
                else:
                    return False
                return True
        return False

    def _paint(self, p):
        points = self._points()
        face = self._host()._face()
        if len(points) == 2 and self._config["show_link"]:
            p.setPen(pen("instrument.draft", 2, dashed=True))
            p.drawLine(points["initial"], points["latest"])
        for key, pos in points.items():
            role = "danger" if key == "initial" else "instrument.draft"
            p.setPen(pen(role, 2.5))
            p.setBrush(ink("bg.base"))
            if key == "initial":
                for angle in (0, 90):
                    p.drawLine(polar(pos, -16, angle), polar(pos, 16, angle))
                p.drawEllipse(disc(pos, 10))
            else:
                p.drawPolygon(QPolygonF([polar(pos, 10, a) for a in (0, 90, 180, 270)]))
            if key == self._selected:
                p.setBrush(Qt.NoBrush)
                p.setPen(pen("focus", 2))
                p.drawEllipse(disc(pos, 20))
            if face.width() >= 430:
                x = max(face.left(), min(face.right()-152, pos.x()-76))
                target = QRectF(x, pos.y()+(22 if key == "initial" else -46), 152, 24)
                if face.contains(target):
                    p.fillRect(target, ink("bg.base", .94))
                    label(p, target, self._description(key), role, "sm", weight="medium")
        if self._selected in points:
            h = 72 if self._expanded else 30
            align_top = points[self._selected].y() > face.center().y()
            left = 56 if align_top else 4
            y = face.top()+4 if align_top else face.bottom()-h-4
            box = QRectF(face.left()+left, y, face.width()-left-4, h)
            p.fillRect(box, ink("bg.elevated", .97))
            line = QRectF(box.x(), box.y(), box.width(), 24)
            label(p, line, self._value("event_id")+"  ·  "+(self._value("source") or self._text("unknown")),
                  weight="semibold")
            if self._expanded:
                values = self._records()[self._selected]
                label(p, line.translated(0, 22), self._description(self._selected), "text.secondary", "sm")
                label(p, line.translated(0, 44), "  ".join(coordinates(self, values[0], "dd")))


class BerthApproach(AxisSelection, DataInstrument):
    """泊位坐标中的垂距与靠离方向。两路速率单独接收，不从船体速度推导。"""

    station_selected = Signal(str, arguments=["station"])
    _title = "M18"
    _fields = {"side": "str", "bow_gap": "m", "stern_gap": "m", "bow_rate": "cm_s?", "stern_rate": "cm_s?"}
    _defaults = {"positive": "closing", "digits": 1}
    _choices = {"positive": ("closing", "opening")}
    _limits = {"digits": (0, 4)}
    _axes = ("bow", "stern")
    _header = 30
    _footer = 10
    _preferred = (580, 288)
    _minimum = (210, 168)

    def _validate_config(self, options):
        if type(options["digits"]) is not int:
            raise ValueError("小数位必须为整数")

    def _selected_changed(self, key):
        self.station_selected.emit(key)

    def _sign(self):
        return {"port": -1, "starboard": 1}.get(self._value("side", trusted=True))

    def _rate(self, key):
        v = self._value(key+"_rate", trusted=True)
        if self._sign() is None or v is None:
            return None
        return v if self._config["positive"] == "closing" else -v

    def _gap(self, key):
        gap = self._value(key+"_gap", trusted=True)
        return gap if gap is not None and gap >= 0 else None

    def _motion(self, key):
        v = self._rate(key)
        if v is None:
            return self._text("unknown") if self._sign() is None else self._text(self.quality(key+"_rate"))
        return self._text("stationary" if v == 0 else "berth_closing" if v > 0 else "berth_opening")

    def _summary(self):
        return " · ".join((self._text("station_"+self._selected), self._motion(self._selected), super()._summary()))

    def _dock(self, face):
        sign = self._sign()
        if sign is None:
            return None, {}
        x = face.right()-18 if sign > 0 else face.left()+18
        gaps = {k: g for k in self._axes if (g := self._gap(k)) is not None}
        scale = face.width()*.56 / max(1., max(gaps.values(), default=0))
        rows = self._rows()
        return x, {k: QPointF(x-sign*g*scale, rows[k].center().y()) for k, g in gaps.items()}

    def _schematic(self, p, face):
        x, points = self._dock(face)
        sign = self._sign()
        if x is None:
            label(p, face, self._text("unknown"), "text.secondary")
            return
        p.fillRect(QRectF(x if sign > 0 else x-18, face.top(), 18, face.height()), ink("instrument.grid", .4))
        p.setPen(pen("text.secondary", 2))
        p.drawLine(QPointF(x, face.top()), QPointF(x, face.bottom()))
        if len(points) == 2:
            bow, stern = points.values()
            across = QPointF(-sign*min(60, face.width()*.22), 0)
            extent = face.height()*.14
            hull = [bow+across*.5-QPointF(0, extent), bow, stern, stern+QPointF(0, extent*.55),
                    stern+across+QPointF(0, extent*.55), stern+across, bow+across]
            p.setBrush(ink("instrument.actual", .09))
            p.setPen(pen("text.primary", 2))
            p.drawPolygon(QPolygonF(hull))
            p.drawLine(bow+across*.5, stern+across*.5)
        for key, pos in points.items():
            selected = self._selected == key
            role = "instrument.actual" if selected else "text.secondary"
            p.setPen(pen(role, 2 if selected else 1, dashed=True))
            p.drawLine(pos, QPointF(x, pos.y()))
            p.setBrush(ink("bg.elevated"))
            p.setPen(pen(role, 2))
            p.drawEllipse(disc(pos, 6 if selected else 4))
            rate = self._rate(key)
            if rate:
                direction = sign if rate > 0 else -sign
                start_x = min(face.right()-42, max(face.left()+42, pos.x()))
                end = QPointF(start_x+direction*30, pos.y()+(16 if key == "bow" else -16))
                p.setPen(pen(role, 2))
                p.drawLine(end-QPointF(direction*30, 0), end)
                marker(p, end, -direction*90, 0, 5, role=role)

    def _draw(self, p, area):
        gap = T("layout.inline.gap")
        side = self._text("berth_"+self._value("side")) if self._sign() else self._text("unknown")
        label(p, QRectF(area.left()+gap, area.top()+4, area.width()-gap*2, 26),
              self._name("side")+"  ·  "+side, weight="semibold")
        digits = self._config["digits"]
        wide = area.width() >= 442
        if wide:
            face = area.adjusted(gap, self._header+gap, -224, -self._footer)
            with clipped(p, face):
                self._schematic(p, face)
        for key, row in self._rows().items():
            if wide:
                row.setLeft(face.right()+gap)
            row = row.adjusted(1, 2, -1, -2)
            if key == self._selected:
                p.setPen(pen("focus"))
                p.setBrush(ink("primary.subtle"))
                p.drawRoundedRect(row, T("radius.sm"), T("radius.sm"))
            heading = self._text("station_"+key)+"  ·  "+self._motion(key)
            label(p, QRectF(row.x(), row.center().y()-28, row.width(), 22), heading, "text.secondary")
            g, r = self._gap(key), self._rate(key)
            distance = (f"{g:.{digits}f} "+self._unit(key+"_gap") if g is not None else
                        self._text(self.quality(key+"_gap") if self.quality(key+"_gap") != "valid" else "invalid"))
            speed = f"{abs(r):.{digits}f} "+self._unit(key+"_rate") if r is not None else self._text("blank")
            label(p, QRectF(row.x(), row.center().y()-6, row.width(), 30), distance+"   "+speed,
                  "instrument.actual" if key == self._selected else "text.primary",
                  "title.sm" if row.width() >= 188 else "md", weight="medium")


class PropellerPitch(DeviceSelector, DataInstrument):
    """可调螺距桨。弧尺两半独立映射到零位两侧，不与转速联动。"""

    shaft_selected = Signal(str, arguments=["shaft_id"])
    _title = "M23"
    _fields = {"shaft_id": "str", "ordered": "float?", "actual": "float", "unit": "str", "zero": "float"}
    _defaults = {"limits": (-100, 100), "positive": "ahead", "shaft_ids": ()}
    _choices = {"positive": ("ahead", "astern")}
    _device_key, _device_list, _device_signal = "shaft_id", "shaft_ids", "shaft_selected"
    _preferred = (580, 270)
    _minimum = (210, 152)

    def _validate_config(self, options):
        super()._validate_config(options)
        if not interval(options["limits"]):
            raise ValueError("桨距范围必须递增")

    def _basis(self):
        v = self._value("zero", trusted=True)
        lo, hi = self._config["limits"]
        if v is not None and lo < v < hi and self._value("unit", trusted=True):
            return v
        return None

    def _angle(self, field):
        zero, v = self._basis(), self._value(field, trusted=True)
        lo, hi = self._config["limits"]
        if zero is None or v is None or not lo <= v <= hi:
            return None
        return (v-zero)/(hi-zero if v >= zero else zero-lo)*72

    def _direction(self, sign):
        if not sign:
            return self._text("pitch_zero")
        return self._text("ahead" if (sign > 0) == (self._config["positive"] == "ahead") else "astern")

    def _caption(self, field):
        angle = self._angle(field)
        if angle is not None:
            state = self._direction(angle)
        elif self._basis() is not None and self.quality(field) == "valid":
            state = self._text("out_of_range")
        else:
            state = self._text("unknown")
        return self._name(field)+" · "+state

    def _format(self, field):
        value = self._value(field)
        if field not in ("ordered", "actual", "zero") or value is None:
            return super()._format(field)
        unit = self._value("unit", trusted=True) or self._text("unknown")
        return f"{value:+g} "+unit

    def _summary(self):
        return " · ".join((self._caption("actual"), self._caption("ordered"), super()._summary()))

    def _draw(self, p, area):
        tab = self._device_tab(p)
        zero = self._basis()
        right = QRectF(tab.right()+4, tab.y(), area.right()-tab.right()-8, tab.height())
        label(p, right, self._name("zero")+"  "+self._format("zero"),
              "text.secondary" if zero is not None else "warning", "sm")
        region = area.adjusted(8, tab.bottom()+6, -8, -6)
        face, boxes, wide = split(region, 2, side=190, breakpoint=420)
        if wide and face.height() >= 134 and zero is not None:
            radius = min((face.width()-40)/2, face.height()-52)
            center = QPointF(face.center().x(), face.bottom()-30)
            arc(p, center, radius, -72, 144, width=2)
            ticks(p, center, radius, -72, 144, 40, minor=radius > 80)
            lo, hi = self._config["limits"]
            for angle, value in ((-72, lo), (0, zero), (72, hi)):
                pos = polar(center, radius-24, angle)
                label(p, QRectF(pos.x()-25, pos.y()-10, 50, 20), f"{value:g}", "text.secondary", "sm")
                if angle:
                    label(p, QRectF(pos.x()-36, center.y()+4, 72, 24), self._direction(angle))
            actual = self._angle("actual")
            if actual is not None:
                arc(p, center, radius+6, 0, actual, "instrument.actual", 3)
                p.setPen(pen("instrument.actual", 3))
                p.drawLine(center, polar(center, radius-12, actual))
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(center, 6))
            order = self._angle("ordered")
            if order is not None:
                marker(p, center, order, radius+8, 6, hollow=True)
        else:
            h = region.height()/2
            boxes = [QRectF(region.x(), region.top()+i*h, region.width(), h) for i in range(2)]
        for i, key in enumerate(("ordered", "actual")):
            readout(self, p, boxes[i], key, caption=self._caption(key), wide=False,
                    role="instrument.actual" if i else "instrument.selected")


class ShaftPower(ColumnAxes, DataInstrument):
    """轴功率、扭矩和转速的分路实测值。检视一个测点不会补算其他通道。"""

    channel_selected = Signal(str, arguments=["field"])
    _title = "M25"
    _fields = {"shaft_id": "str", "speed": "rpm?", "torque": "kn_m?", "power": "kw?"}
    _defaults = {"show_sign": True, "torque_digits": 1}
    _limits = {"torque_digits": (0, 4)}
    _axes = ("speed", "torque", "power")
    _preferred = (600, 280)
    _minimum = (218, 204)

    def _validate_config(self, options):
        if type(options["torque_digits"]) is not int:
            raise ValueError("扭矩小数位必须为整数")

    def _selected_changed(self, key):
        self.channel_selected.emit(key)

    def _format(self, field):
        v = self._value(field)
        if field not in self._axes or v is None:
            return super()._format(field)
        sign = "+" if self._config["show_sign"] and v > 0 else ""
        digits = self._config["torque_digits"]
        value = f"{v:.{digits}f}" if field == "torque" else f"{v:g}"
        return sign+value+" "+self._unit(field)

    def _stamp(self, key):
        reading = self._channels.readings[key]
        meta = self.data().meta if self.data() is not None else None
        source = reading.source or (meta.source if meta else "")
        at = reading.sampled_at or (meta.sampled_at if meta else None)
        when = at.isoformat(timespec="seconds") if at else self._text("blank")
        return " · ".join(filter(None, (self._name(key), self._text(self.quality(key)), source, when)))

    def _summary(self):
        return self._stamp(self._selected)+" · "+super()._summary()

    def _schematic(self, p, rows):
        y = rows["speed"].center().y()-27
        left, right = rows["speed"].center().x(), rows["power"].center().x()
        p.setPen(pen("instrument.grid", 10))
        p.drawLine(QPointF(left, y), QPointF(right, y))
        for key, box in rows.items():
            x = box.center().x()
            known = self.quality(key) == "valid"
            color = "instrument.actual" if known else "text.secondary"
            p.setPen(pen(color, 2 if self._selected == key else 1, dashed=not known))
            p.setBrush(ink("bg.elevated"))
            if key == "speed":
                p.drawRoundedRect(QRectF(x-38, y-10, 76, 26), 3, 3)
                for i in range(4):
                    p.drawRect(QRectF(x-34+i*18, y-18, 12, 14))
            elif key == "torque":
                for offset in (-24, 16):
                    p.drawRect(QRectF(x+offset, y-12, 8, 24))
                p.drawRoundedRect(QRectF(x-13, y-16, 26, 32), 4, 4)
            else:
                pos = QPointF(x, y)
                for a in range(0, 360, 90):
                    p.drawPolygon(QPolygonF([pos, polar(pos, 22, a), polar(pos, 26, a+30),
                                             polar(pos, 17, a+50)]))
                p.drawEllipse(disc(pos, 5))
            p.setPen(pen(color, dashed=True))
            p.drawLine(QPointF(x, y+26), QPointF(x, box.bottom()-56))

    def _draw(self, p, area):
        label(p, QRectF(8, 4, area.width()-16, self._header),
              self._name("shaft_id")+"  "+self._format("shaft_id"), weight="semibold")
        rows = self._rows()
        wide = self._wide()
        if wide:
            self._schematic(p, rows)
        for key, box in rows.items():
            if wide:
                box.setTop(box.bottom()-56)
            readout(self, p, box.adjusted(2, 0, -2, 0), key, wide=False, selected=key == self._selected,
                    role="instrument.actual" if self.quality(key) == "valid" else "text.secondary")
        box = QRectF(8, area.bottom()-self._footer, area.width()-16, self._footer)
        stamp = self._stamp(self._selected)
        if area.width() >= 400:
            label(p, box, stamp, "text.secondary", "sm")
        else:
            box.setHeight(box.height()/2)
            name, _, time = stamp.rpartition(" · ")
            label(p, box, name, "text.secondary", "sm")
            label(p, box.translated(0, box.height()), time, "text.secondary", "sm")


class MarineFuelEndurance(DataInstrument):
    """余量和预测使用独立通道。仅在有有效航速基准时展示航程，不由余量推算。"""

    estimate_inspected = Signal(str, arguments=["speed_ref"])
    _title = "M27"
    _fields = {"flow": "l_h", "available": "l", "capacity": "l", "hours": "h?", "range_nm": "nm?", "speed_ref": "str"}
    _defaults = {"show_capacity": True, "digits": 1}
    _limits = {"digits": (0, 4)}
    _preferred = (588, 258)
    _minimum = (226, 202)

    def _validate_config(self, options):
        if type(options["digits"]) is not int:
            raise ValueError("小数位必须为整数")

    def _ref(self):
        ref = self._value("speed_ref", trusted=True)
        return ref if ref in ("SOG", "STW") else None

    def _ratio(self):
        v = self._value("available", trusted=True)
        total = self._value("capacity", trusted=True)
        if v is not None and total is not None and total > 0 and 0 <= v <= total:
            return v/total
        return None

    def _format(self, field):
        v = self._value(field)
        if field == "speed_ref":
            return self._text("ref_"+self._ref().lower()) if self._ref() else self._text("unknown")
        if v is None:
            return self._text(self.quality(field))
        if v < 0 or (field == "capacity" and not v):
            return self._text("invalid")
        if field == "range_nm" and self._ref() is None:
            return self._text("no_prediction")
        return f"{v:.{self._config['digits']}f} "+self._unit(field)

    def _predictions(self):
        gap = T("layout.inline.gap")
        height = min(112 if self.width() < 486 else 94, self.height()*.43)
        return QRectF(gap, self.height()-height-gap, self.width()-2*gap, height)

    def _inspect(self):
        self._details = True
        self._detail_index = tuple(self._fields).index("speed_ref")
        self.update()
        if ref := self._ref():
            self.estimate_inspected.emit(ref)

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Enter, Qt.Key_Return) and not event.isAutoRepeat():
            self._inspect()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._details and self._predictions().contains(event.position()):
            self._inspect()
            return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        pred = self._predictions()
        w = pred.width()
        compact = area.width() < 486
        measured = QRectF(pred.x(), pred.x(), w, pred.top()-2*pred.x())
        if self._config["show_capacity"]:
            ratio = self._ratio()
            bar = QRectF(measured.x()+6, measured.bottom()-34, w-12, 10)
            p.setPen(pen("instrument.grid", dashed=ratio is None))
            p.setBrush(ink("bg.muted"))
            p.drawRoundedRect(bar, 4, 4)
            sub = self._format("capacity")
            if ratio is not None:
                p.fillRect(QRectF(bar.x(), bar.y(), bar.width()*ratio, bar.height()), ink("instrument.actual"))
                sub = f"{ratio:.0%}   /   "+sub
            label(p, QRectF(bar.x(), bar.bottom(), bar.width(), 24),
                  self._name("capacity")+"   "+sub, "text.secondary", "sm")
            measured.adjust(0, 0, 0, -36)
        for i, key in enumerate(("available", "flow")):
            cell = QRectF(measured.x()+i*w/2, measured.y(), w/2, measured.height())
            readout(self, p, cell, key, wide=not compact, role="instrument.actual" if not i else "text.primary")
        p.setBrush(ink("bg.muted"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(pred, T("radius.md"), T("radius.md"))
        for i, key in enumerate(("hours", "range_nm")):
            width = w/(2 if compact else 3)
            box = QRectF(pred.x()+i*width, pred.y(), width, pred.height()-(28 if compact else 0))
            readout(self, p, box, key, wide=False, role="instrument.selected")
        if compact:
            box = QRectF(pred.x(), pred.bottom()-28, w, 28)
            label(p, box, self._name("speed_ref")+" · "+self._format("speed_ref"), "text.secondary", "sm")
        else:
            readout(self, p, QRectF(pred.x()+2*w/3, pred.y(), w/3, pred.height()), "speed_ref", wide=False)


class MarineSwitchboard(RecordRows, PanelInstrument):
    """只读配电板。机组用母线编号关联，未知断路器与母联均留出断口。"""

    node_selected = Signal(str, arguments=["node_id"])
    _title = "M28"
    _fields = {"generators": "record[]", "buses": "record[]", "tie": "str"}
    _defaults = {"show_frequency": True, "layout": "split"}
    _choices = {"layout": ("split", "list")}
    _selection_signal = "node_selected"
    _id_column = "generators"
    _head_height, _foot_height = 36, 40
    _row_height, _compact_width = 44, 310
    _minimum = (238, 224)

    def _identifiers(self):
        for column in ("generators", "buses"):
            for i, row in enumerate(sequence(self._value(column, trusted=True))):
                if isinstance(row, Mapping):
                    v = member(row.get("id"), "str", self._now(), trusted=True)[0]
                    if v:
                        yield v, (column, i)

    def _at(self, key, field, kind="str"):
        if key not in self._index:
            return None, "missing"
        source, i = self._index[key]
        return member(self._value(source)[i].get(field), kind, self._now())

    def _bus_id(self, key):
        if self._index[key][0] == "buses":
            return key
        v, state = self._at(key, "bus")
        if state == "valid" and v in self._index and self._index[v][0] == "buses":
            return v
        return None

    def _topology(self):
        groups = {k: [] for k, (source, _) in self._index.items() if source == "buses"}
        for k, (source, _) in self._index.items():
            if source == "generators":
                groups.setdefault(self._bus_id(k), []).append(k)
        return groups

    def _ordered(self):
        return tuple(k for bus, nodes in self._topology().items() for k in (*nodes, bus) if k is not None)

    def _contact(self, key=None):
        if key is None:
            value, state = self._value("tie"), self.quality("tie")
        else:
            value, state = self._at(key, "breaker")
        return {"closed": True, "open": False}.get((value or "").lower()) if state == "valid" else None

    def _position(self, key=None):
        state = self._contact(key)
        return self._text("unknown" if state is None else "breaker_closed" if state else "breaker_open")

    def _heading(self):
        return self._name("tie")+"  "+self._position()

    def _metrics(self, key):
        if self._index[key][0] == "generators":
            return self._cell(key, "power", "kw")+"  ·  "+self._position(key)
        text = self._cell(key, "volts", "v")
        if self._config["show_frequency"]:
            text += "   "+self._cell(key, "frequency", "hz", digits=1)
        return text

    def _summary(self):
        k = self._selected
        if k is None:
            return super()._summary()
        bus = self._bus_id(k)
        return " · ".join((k, self._metrics(k), self._text("gen_bus")+" "+(bus or self._text("unknown")),
                           self._heading()))

    def _split(self):
        if self._config["layout"] == "list" or self.height() < 212 or self.width() < 386:
            return False
        group = self._topology()
        return (1 <= len(group) <= 2 and None not in group
                and self.width() >= len(group)*max(212, max(map(len, group.values()))*136))

    def _boxes(self):
        if not self._split():
            return super()._boxes()
        gap = T("layout.inline.gap")
        groups = self._topology()
        w = (self.width()-2*gap)/len(groups)
        h = self.height()-self._foot_height-gap
        boxes = {}
        for i, (bus, nodes) in enumerate(groups.items()):
            x = gap+i*w
            for j, k in enumerate(nodes):
                boxes[k] = QRectF(x+j*w/len(nodes), gap, w/len(nodes), h*.64)
            boxes[bus] = QRectF(x, gap+h*.64, w, h*.36)
        return boxes

    def _draw_row(self, p, row, key, selected):
        name = self._text("gen_bus")+" "+key if key == self._bus_id(key) else (
            key+"  →  "+(self._bus_id(key) or self._text("unknown")))
        if row.width() < 324:
            row.setHeight(row.height()/2)
            label(p, row, name, weight="medium")
            label(p, row.translated(0, row.height()), self._metrics(key), "text.secondary", "sm")
        else:
            label(p, row.adjusted(0, 0, -row.width()*.6, 0), name, align=Qt.AlignLeft)
            label(p, row.adjusted(row.width()*.4, 0, 0, 0), self._metrics(key), align=Qt.AlignRight)

    def _draw(self, p, area):
        if not self._split():
            super()._draw(p, area)
            return
        boxes = self._boxes()
        focus = self._bus_id(self._selected)
        contacts = []
        for bus, nodes in self._topology().items():
            box = boxes[bus]
            y = box.top()+6
            role = "instrument.actual" if bus == focus else "text.secondary"
            p.setPen(pen(role, 4))
            a, b = QPointF(box.left()+24, y), QPointF(box.right()-24, y)
            p.drawLine(a, b)
            contacts.extend((a, b))
            label(p, QRectF(box.x(), y+4, box.width(), 24), self._text("gen_bus")+" "+bus, role, weight="medium")
            label(p, box.adjusted(0, 34, 0, 0), self._metrics(bus), "text.primary", "title.sm", weight="medium")
            for k in nodes:
                col = boxes[k]
                x = col.center().x()-24
                radius = min(29, col.height()*.21)
                point = QPointF(x, col.top()+radius+5)
                contact = self._contact(k)
                wire = role if contact is True else "instrument.grid"
                p.setPen(pen(role, 2))
                p.setBrush(ink("bg.muted"))
                p.drawEllipse(disc(point, radius))
                label(p, disc(point, radius-1), k, role, weight="medium")
                label(p, QRectF(point.x()+radius+4, point.y()-14, col.right()-x-radius-5, 28),
                      self._cell(k, "power", "kw"), "text.primary", "sm", align=Qt.AlignLeft)
                mid = (point.y()+radius+y)/2
                a, b = QPointF(x, mid-13), QPointF(x, mid+13)
                p.setPen(pen(wire, 2, dashed=contact is None))
                p.drawLine(point+QPointF(0, radius), a)
                p.drawLine(b, QPointF(x, y))
                breaker(p, a, b, contact, "instrument.draft" if contact is not True else role)
                label(p, QRectF(x+22, mid-14, col.right()-x-24, 28), self._position(k), "text.secondary", "sm",
                      align=Qt.AlignLeft)
        if len(contacts) == 4:
            breaker(p, contacts[1], contacts[2], self._contact(), "instrument.draft")
        p.setBrush(Qt.NoBrush)
        p.setPen(pen("focus"))
        p.drawRoundedRect(boxes[self._selected].adjusted(1, 1, -1, -1), T("radius.sm"), T("radius.sm"))
        label(p, QRectF(8, area.bottom()-self._foot_height, area.width()-16, self._foot_height),
              self._summary() if self._expanded else self._heading(), "text.secondary")


class BilgeMonitor(DeviceSelector, DataInstrument):
    """高位开关与模拟液位相互独立。泵状态由外部反馈，浏览不会触发设备动作。"""

    space_selected = Signal(str, arguments=["space"])
    _title = "M31"
    _fields = {"space": "str", "high": "bool?", "level": "cm?", "pump": "str", "pump_fault": "bool?"}
    _defaults = {"show_section": True, "scale_cm": 60, "spaces": ()}
    _limits = {"scale_cm": (.01, 1e6)}
    _device_key, _device_list, _device_signal = "space", "spaces", "space_selected"
    _preferred, _minimum = (572, 286), (210, 212)

    def _fraction(self):
        level = self._value("level", trusted=True)
        if level is not None and 0 <= level <= self._config["scale_cm"]:
            return level/self._config["scale_cm"]
        return None

    def _format(self, key):
        v = self._value(key, trusted=True)
        if v is None:
            return self._text(self.quality(key))
        if key == "high":
            return self._text("bilge_trip" if v else "bilge_clear")
        if key == "pump_fault":
            return self._text("feedback_fault" if v else "feedback_ok")
        if key == "pump" and v in ("running", "stopped"):
            return self._text("pump_"+v)
        if key == "level" and self._fraction() is None:
            return self._text("out_of_range")+"  "+super()._format(key)
        return super()._format(key)

    def _section(self, p, box):
        sump = box.adjusted(40, 24, -box.width()*.38, -18)
        tank(p, sump, self._fraction())
        for i in range(5):
            y = sump.bottom()-i*sump.height()/4
            p.setPen(pen("text.secondary"))
            p.drawLine(QPointF(sump.left()-5, y), QPointF(sump.left(), y))
            label(p, QRectF(box.left(), y-10, 32, 20), f"{self._config['scale_cm']*i/4:g}", "text.secondary", "xs")
        state = self._value("high", trusted=True)
        role = "instrument.draft" if state is True else "text.secondary"
        indicator = QRectF(sump.x(), box.top(), sump.width(), 22)
        label(p, indicator, self._name("high")+" · "+self._format("high"), role, "sm", weight="medium")
        middle = QPointF(box.right()-box.width()*.17, sump.center().y())
        active = self._value("pump", trusted=True)
        fault = self._value("pump_fault", trusted=True)
        role = "danger" if fault else "instrument.actual" if active == "running" else "text.secondary"
        pipe = QPolygonF([sump.center()+QPointF(0, sump.height()*.4),
                          QPointF(sump.center().x(), sump.bottom()-38),
                          QPointF(middle.x(), sump.bottom()-38), QPointF(middle.x(), sump.top()),
                          QPointF(box.right()-4, sump.top())])
        p.setPen(pen("bg.base", 5))
        p.drawPolyline(pipe)
        p.setPen(pen(role, 2, dashed=active is None))
        p.drawPolyline(pipe)
        p.setBrush(ink("bg.elevated"))
        p.drawEllipse(disc(middle, 18))
        if active == "running":
            marker(p, middle, 180, -8, 8, role=role)
        else:
            label(p, disc(middle, 16), self._text("pump_symbol") if active else "?", role)
        label(p, QRectF(sump.right(), sump.bottom(), box.right()-sump.right(), 20),
              self._name("pump"), role, "sm")

    def _draw(self, p, area):
        tab = self._device_tab(p)
        gap = T("layout.inline.gap")
        box = area.adjusted(gap, tab.bottom()+4, -gap, -gap)
        wide = self._config["show_section"] and area.width() >= 446
        if wide:
            self._section(p, box.adjusted(0, 0, -188, 0))
            box.setLeft(box.right()-172)
        for i, k in enumerate(("level", "high", "pump", "pump_fault")):
            row = QRectF(box.x(), box.top()+i*box.height()/4, box.width(), box.height()/4)
            v = self._value(k, trusted=True)
            role = ("danger" if k == "pump_fault" and v else "instrument.draft" if k == "high" and v
                    else "instrument.actual" if k == "pump" and v == "running" else "text.primary")
            if row.height() >= 48 and wide:
                readout(self, p, row, k, role=role, wide=False)
            else:
                label(p, row.adjusted(0, 0, -row.width()*.56, 0), self._name(k), "text.secondary", "sm",
                      align=Qt.AlignLeft)
                label(p, row.adjusted(row.width()*.44, 0, 0, 0), self._format(k), role,
                      align=Qt.AlignRight, weight="medium")


class DraftAndTrim(ColumnAxes, DataInstrument):
    """水尺按船艉、船舯、船艏排列，纵倾读数与正向定义来自宿主。"""

    station_selected = Signal(str, arguments=["station"])
    _title = "M33"
    _fields = {"forward": "m?", "midship": "m?", "aft": "m?", "trim": "m?", "positive": "str"}
    _defaults = {"digits": 2, "show_midship": True}
    _limits = {"digits": (0, 4)}
    _axes = ("aft", "midship", "forward")
    _header, _footer = 36, 34
    _preferred, _minimum = (610, 292), (240, 210)

    def _validate_config(self, options):
        if type(options["digits"]) is not int:
            raise ValueError("小数位必须为整数")

    def _order(self):
        return self._axes if self._config["show_midship"] else ("aft", "forward")

    def _configured(self, previous):
        if self._selected not in self._order():
            self._selected = self._order()[0]
        self._accessible()

    def _selected_changed(self, key):
        self.station_selected.emit(key)

    def _format(self, key):
        v = self._value(key, trusted=True)
        if v is None:
            return self._text(self.quality(key))
        if key == "positive":
            return self._text("trim_"+v) if v in ("aft", "forward") else self._text("unknown")
        if key != "trim" and v < 0:
            return self._text("invalid")
        prefix = "+" if key == "trim" and v > 0 else ""
        return prefix+f"{v:.{self._config['digits']}f} "+self._unit(key)

    def _direction(self):
        side = self._value("positive", trusted=True)
        trim = self._value("trim", trusted=True)
        if trim is None or side not in ("aft", "forward"):
            return self._text("unknown")
        if trim == 0:
            return self._text("trim_even")
        return self._text("trim_aft" if (trim > 0) == (side == "aft") else "trim_forward")

    def _summary(self):
        return " · ".join((self._describe(self._selected), self._describe("trim"),
                           self._direction(), self._describe("positive")))

    def _draw_section(self, p, area, rows):
        box = area.adjusted(12, self._header+8, -12, -self._footer-64)
        y = box.top()+box.height()*.36
        depth = box.bottom()-y-6
        p.fillRect(QRectF(box.left(), y, box.width(), depth+6), ink("instrument.actual", .09))
        p.setPen(pen("instrument.actual", 1.5))
        p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
        values = {k: self._value(k, trusted=True) for k in rows}
        scale = max((v for v in values.values() if v is not None), default=0)
        tips = {k: QPointF(rows[k].center().x(), y+depth*(v/scale if scale else 0))
                for k, v in values.items() if v is not None and v >= 0}
        p.setPen(pen("text.secondary", 2))
        start, end = box.left()+6, box.right()-6
        deck = QPolygonF([QPointF(start, y), QPointF(start-4, y-14),
                          QPointF(end-50, y-14), QPointF(end-44, y-20), QPointF(end+4, y-20),
                          QPointF(end, y)])
        p.drawPolyline(deck)
        if len(tips) == len(rows):
            p.drawPolyline(QPolygonF([deck.first(), *tips.values(), deck.last()]))
        for key, pos in tips.items():
            origin = QPointF(pos.x(), y)
            role = "instrument.actual" if self._selected == key else "text.secondary"
            p.setPen(pen(role, 3 if self._selected == key else 1.5, dashed=key != self._selected))
            p.drawLine(origin, pos)
            if pos.y()-y > 16:
                marker(p, origin, 180, 0, 4, role=role)
                marker(p, pos, 0, 0, 4, role=role)
            else:
                p.drawPoint(pos)

    def _draw(self, p, area):
        rows = self._rows()
        header = self._name("trim")+"  "+self._format("trim")+"   ·   "+self._direction()
        label(p, QRectF(6, 0, area.width()-12, self._header), header, weight="semibold")
        if self._wide():
            self._draw_section(p, area, rows)
        for key, row in rows.items():
            if self._wide():
                row.setTop(row.bottom()-56)
            readout(self, p, row.adjusted(2, 1, -2, -1), key, wide=False, selected=key == self._selected)
        label(p, QRectF(6, area.bottom()-self._footer, area.width()-12, self._footer),
              self._name("positive")+"  ·  "+self._format("positive"), "text.secondary", "sm")


class TideStationCurve(SampleCurve, DataInstrument):
    """潮位和外部极值时刻。换站或更换垂直基准后重新选取最近实测，不推算水深。"""

    sample_selected = Signal(int, arguments=["index"])
    _title = "M34"
    _fields = {"station": "str", "datum": "str", "samples": "record[]", "turns": "record[]"}
    _defaults = {"time_zone": "UTC", "show_extrema": True}
    _track = False

    def _basis(self):
        return self._value("station", trusted=True), self._value("datum", trusted=True)

    def _samples(self):
        if not self._basis()[0]:
            return
        now = self._now()
        for i, row in enumerate(sequence(self._value("samples", trusted=True))):
            if not isinstance(row, Mapping):
                continue
            at = member(row.get("at"), "datetime", now, trusted=True)[0]
            if at is not None:
                forecast = member(row.get("forecast"), "bool", now, trusted=True)[0]
                height = member(row.get("height"), "m", now, trusted=True)[0] if forecast is not None else None
                yield i, (at.timestamp(), height, forecast, at)

    def _first(self):
        return next((i for i in reversed(self._points) if self._points[i][2] is False
                     and self._points[i][1] is not None), super()._first())

    def _changed(self, previous):
        now = self._now()
        turns = []
        for row in sequence(self._value("turns", trusted=True)):
            if isinstance(row, Mapping):
                when = member(row.get("at"), "datetime", now, trusted=True)[0]
                high = member(row.get("high"), "bool", now, trusted=True)[0]
                if when is not None and high is not None:
                    turns.append((when.timestamp(), when, high))
        self._turns = sorted(turns, key=lambda v: v[0])
        super()._changed(previous)

    def _empty_text(self):
        key = "station" if not self._basis()[0] else "samples"
        state = self.quality(key)
        return self._text("empty" if state == "valid" else state)

    def _heading(self):
        station, datum = self._basis()
        return "  ·  ".join((station, self._name("datum")+" "+(datum or self._text("unknown")),
                             self._text("unit.m"), self._config["time_zone"]))

    def _tick(self, row):
        return self._time(row[3])

    def _sample_text(self):
        _, height, forecast, at = self._points[self._selected]
        state = self._text("unknown" if forecast is None else "forecast" if forecast else "measured")
        value = f"{height:g} "+self._text("unit.m") if height is not None else self._text("missing")
        return " · ".join((self._time(at, self.width() >= 490), state, value))

    def _turn_label(self, turn):
        _, when, high = turn
        return self._text("tide_high" if high else "tide_low")+"  "+self._time(when)

    def _note(self):
        if not self._config["show_extrema"]:
            return ""
        x = self._points[self._selected][0]
        nxt = next((turn for turn in self._turns if turn[0] > x), None)
        if self.width() < 428:
            return self._text("next_turn")+"  ·  "+(self._turn_label(nxt) if nxt else self._text("blank"))
        prev = next((turn for turn in reversed(self._turns) if turn[0] <= x), None)
        return "      ".join(self._turn_label(v) for v in (prev, nxt) if v) or self._text("missing")

    def _marks(self, p, box, position):
        if not self._config["show_extrema"] or self.width() < 428:
            return
        first, last = self._points[next(iter(self._points))][0], self._points[next(reversed(self._points))][0]
        stamps = {row[0]: i for i, row in self._points.items() if row[1] is not None}
        last_x = -120
        for t, stamp, high in self._turns:
            if not first <= t <= last:
                continue
            x = self._x(t)
            if x-last_x < 78:
                continue
            last_x = x
            p.setPen(pen("instrument.draft", dashed=True))
            if t in stamps:
                pos = position(stamps[t])
                p.drawLine(QPointF(x, box.top()), pos)
                p.setBrush(ink("bg.base"))
                p.setPen(pen("instrument.draft", 2))
                p.drawEllipse(disc(pos, 5))
            else:
                p.drawLine(QPointF(x, box.top()), QPointF(x, box.bottom()))
            label(p, QRectF(x-30, box.top()-21, 60, 20), self._time(stamp), "instrument.draft", "sm")


class BridgeWatchStatus(DataInstrument):
    """驾驶台值班报告。使用设备给出的阶段与余时，控件不计时、不确认也不复位。"""

    phase_inspected = Signal(str, arguments=["phase"])
    _title = "M41"
    _fields = {"mode": "str", "phase": "str", "remaining": "s?", "fault": "bool?", "online": "bool"}
    _defaults = {"show_stages": True, "format": "mm_ss",
                 "stages": ("dormant", "visual", "stage1", "stage2", "stage3")}
    _choices = {"format": ("mm_ss", "seconds")}
    _preferred, _minimum = (612, 258), (242, 200)

    def _validate_config(self, options):
        keys = options["stages"]
        if (not isinstance(keys, tuple) or not keys or not all(isinstance(k, str) and k for k in keys)
                or len(set(keys)) != len(keys)):
            raise ValueError("请提供非空且唯一的设备阶段序列")

    def _stage(self, key):
        if key in self._defaults["stages"] or key in ("manual_on", "manual_off", "auto"):
            return self._text("watch_"+key)
        return self._text("stage."+key, key)

    def _report(self):
        reading = self._channels.readings["phase"]
        at = reading.sampled_at or (self.data().meta.sampled_at if self.data() is not None else None)
        return self._text("device_report")+"  "+(at.isoformat(timespec="seconds") if at else self._text("unknown"))

    def _format(self, key):
        v = self._value(key, trusted=True)
        if v is None:
            return self._text(self.quality(key))
        if key in ("mode", "phase"):
            return self._stage(v)
        if key == "online":
            return self._text("device_link" if v else "device_lost")
        if key == "fault":
            return self._text("feedback_fault" if v else "feedback_ok")
        if key == "remaining":
            if self._value("online", trusted=True) is not True:
                return self._text("blank")
            if v < 0:
                return self._text("invalid")
            if self._config["format"] == "seconds":
                return f"{v:g} "+self._unit(key)
            minutes, seconds = divmod(int(v), 60)
            return f"{minutes:02}:{seconds:02}"
        return super()._format(key)

    def _summary(self):
        return super()._summary()+" · "+self._report()

    def _band(self):
        box = QRectF(self.rect()).adjusted(10, 46, -10, -48)
        if (self._config["show_stages"] and box.width() >= len(self._config["stages"])*66+176):
            box.adjust(0, 0, -176, 0)
        return box

    def _inspect(self):
        self._details = True
        self._detail_index = 1
        self.update()
        if phase := self._value("phase", trusted=True):
            self.phase_inspected.emit(phase)

    def mousePressEvent(self, event):
        if (event.button() == Qt.LeftButton and not self._details
                and self._band().contains(event.position())):
            self._inspect()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Enter, Qt.Key_Return) and not event.isAutoRepeat():
            self._inspect()
            return
        super().keyPressEvent(event)

    def _draw(self, p, area):
        online = self._value("online", trusted=True) is True
        role = "instrument.actual" if online else "instrument.draft"
        title = QRectF(8, 6, area.width()-16, 32)
        label(p, title.adjusted(0, 0, -title.width()*.52, 0), self._format("mode"), align=Qt.AlignLeft)
        fault = "  ·  "+self._format("fault") if online else ""
        label(p, title.adjusted(title.width()*.48, 0, 0, 0), self._format("online")+fault,
              "danger" if self._value("fault") else role, "sm", align=Qt.AlignRight)
        band = self._band()
        if band.right() < area.right()-80:
            stages = self._config["stages"]
            step = band.width()/len(stages)
            y = band.center().y()-16
            p.setPen(pen("instrument.grid", 3))
            p.drawLine(QPointF(band.left()+step/2, y), QPointF(band.right()-step/2, y))
            for i, name in enumerate(stages):
                selected = online and self._value("phase", trusted=True) == name
                color = "instrument.actual" if selected else "text.secondary"
                x = band.left()+step*(i+.5)
                p.setPen(pen(color, 2))
                p.setBrush(ink(color if selected else "bg.base"))
                p.drawEllipse(disc(QPointF(x, y), 9 if selected else 6))
                label(p, QRectF(x-step/2, y+14, step, 26), self._stage(name), color, "sm")
            timer = QRectF(band.right()+8, band.y(), 168, band.height())
        else:
            timer = band.adjusted(0, 30, 0, 0)
        label(p, QRectF(timer.x(), timer.center().y()-32, timer.width(), 22),
              self._name("remaining"), "text.secondary", "sm")
        label(p, QRectF(timer.x(), timer.center().y()-10, timer.width(), 42),
              self._format("remaining"), role, "display", weight="semibold")
        detail = self._name("phase")+"   "+self._format("phase") if online else self._report()
        if timer.width() == band.width():
            label(p, QRectF(band.x(), band.top(), band.width(), 24),
                  self._format("phase") if online else self._text("device_lost"), role, "title.sm")
            if online:
                detail = self._text("target_locked")
        label(p, QRectF(6, area.bottom()-46, area.width()-12, 42), detail, "text.secondary", "sm")


class VoyageRecorderStatus(RecordRows, DataInstrument):
    """记录仪各路时间片。以最后写入时刻为右端点，不跟随本机时钟推进历史数据。"""

    channel_selected = Signal(str, arguments=["channel_id"])
    _title = "M42"
    _fields = {"mode": "str", "channels": "record[]", "written_at": "datetime?",
               "storage_fault": "bool?", "online": "bool"}
    _defaults = {"interval_s": 5, "time_zone": "UTC"}
    _limits = {"interval_s": (.001, 86400)}
    _selection_signal = "channel_selected"
    _id_column = "channels"
    _head_height, _title_height, _foot_height = 62, 34, 56
    _row_height, _compact_width = 42, 360
    _minimum = (254, 226)

    def _validate_config(self, options):
        _zone(options["time_zone"])

    def _heading(self):
        mode = self._value("mode", trusted=True)
        label = self._text("vdr_"+mode) if mode in ("record", "replay") else self._format("mode")
        return label if self._value("online", trusted=True) is True else self._text("device_lost")+" · "+label

    def _stamp(self):
        at = self._value("written_at", trusted=True)
        if at is None:
            return self._text(self.quality("written_at"))
        return at.astimezone(_zone(self._config["time_zone"])).strftime("%Y-%m-%d %H:%M:%S %Z")

    def _changed(self, previous):
        self._interval_index = 0
        super()._changed(previous)

    def _selection_changed(self, key):
        self._interval_index = 0
        super()._selection_changed(key)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            gaps = self.missing_intervals(self._selected)
            if len(gaps) > 1:
                step = -1 if event.key() == Qt.Key_Left else 1
                self._interval_index = (self._interval_index+step) % len(gaps)
                self.update()
                return
        super().keyPressEvent(event)

    def _samples(self, key):
        values, status = self._at(key, "samples", "str[]")
        now = self._now()
        if status != "valid":
            return ()
        return tuple(member(v, "str", now, trusted=True)[0] for v in sequence(values))

    def missing_intervals(self, channel_id: str) -> tuple:
        """相对 written_at 的缺测半开区间，单位秒。无时间片时返回空序列。"""
        values = self._samples(channel_id)
        length = len(values)
        step = self._config["interval_s"]
        start = None
        result = []
        for i in range(length+1):
            if i < length and values[i] not in ("valid", "ok"):
                if start is None:
                    start = i
            elif start is not None:
                result.append(((start-length)*step, (i-length)*step))
                start = None
        return tuple(result)

    def _interval(self, offset):
        at = self._value("written_at", trusted=True)
        if at is not None:
            try:
                stamp = at.astimezone(timezone.utc)+timedelta(seconds=offset)
                local = stamp.astimezone(_zone(self._config["time_zone"]))
                return local.strftime("%H:%M:%S" if self._config["interval_s"] >= 1 else "%H:%M:%S.%f")
            except OverflowError:
                pass
        return f"{offset:g} "+self._text("unit.s")

    def _state(self, key):
        if not self._samples(key):
            return self._text("missing")
        return self._text("vdr_interrupted" if self.missing_intervals(key) else "vdr_ok")

    def _storage(self):
        v = self._value("storage_fault", trusted=True)
        state = self._text("feedback_fault" if v else "feedback_ok") if v is not None else self._text("unknown")
        return self._text("vdr_storage")+"  "+state

    def _gaps(self, key):
        return "   ".join(self._interval(start)+" – "+self._interval(end)
                          for start, end in self.missing_intervals(key))

    def _summary(self):
        k = self._selected
        if k is None:
            return super()._summary()
        return " · ".join(filter(None, (self._heading(), self._stamp(), self._storage(), k,
                                         self._state(k), self._gaps(k))))

    def _draw(self, p, area):
        super()._draw(p, area)
        label(p, QRectF(8, self._title_height, area.width()-16, 24), self._stamp(),
              "text.secondary", "sm", align=Qt.AlignLeft)
        if not self._index:
            label(p, QRectF(8, area.bottom()-46, area.width()-16, 36), self._storage(), "text.secondary")

    def _draw_row(self, p, row, key, selected):
        values = self._samples(key)
        state = self._state(key)
        compact = row.width() < 350
        h = row.height()/2 if compact else row.height()
        name = QRectF(row.x(), row.y(), row.width(), h)
        label(p, name.adjusted(0, 0, -(96 if compact else row.width()-118), 0), key,
              weight="medium", align=Qt.AlignLeft)
        label(p, name.adjusted(name.width()-94, 0, 0, 0), state,
              "instrument.draft" if not values or self.missing_intervals(key) else "text.secondary",
              "sm", align=Qt.AlignRight)
        strip = name.translated(0, h) if compact else name.adjusted(126, 0, -98, 0)
        if not values:
            return
        # 压缩时一个格子的任一采样中断都应保留。
        count = min(len(values), max(1, int(strip.width()/7)))
        w = strip.width()/count
        for i in range(count):
            part = values[i*len(values)//count:(i+1)*len(values)//count]
            ok = all(v in ("ok", "valid") for v in part)
            box = QRectF(strip.left()+i*w+1, strip.center().y()-7, w-2, 14)
            p.fillRect(box, ink("instrument.actual" if ok else "instrument.grid", .72))
            if not ok:
                p.setPen(pen("instrument.draft", 2))
                p.drawLine(box.bottomLeft(), box.topRight())

    def _draw_footer(self, p, box):
        key = self._selected
        gaps = self.missing_intervals(key)
        title = self._storage()+"     "+self._text("vdr_gaps")+"  "+str(len(gaps))
        line = QRectF(box.x(), box.y(), box.width(), box.height()/2)
        label(p, line, title, "danger" if self._value("storage_fault") else "text.secondary", "sm")
        text = self._state(key)
        if gaps:
            index = self._interval_index % len(gaps)
            start, end = gaps[index]
            count = f"‹  {index+1} / {len(gaps)}  ›   " if len(gaps) > 1 else ""
            text = count+self._interval(start)+" – "+self._interval(end)
        label(p, line.translated(0, line.height()), text,
              "instrument.draft" if gaps else "text.secondary", "sm")


class NavtexInbox(IndexedSelection, PanelInstrument):
    """收件箱按接收记录定位，正文只读。已读状态由宿主更新，保留原始报文与重传。"""

    message_opened = Signal(int, arguments=["index"])
    _title = "M43"
    _fields = {"messages": "record[]"}
    _defaults = {"time_zone": "UTC", "unread_first": True}
    _id_column, _record_key = "messages", "station"
    _minimum, _preferred = (260, 238), (686, 342)

    def __init__(self, parent=None, *, clock=None):
        self._body = None
        super().__init__(parent, clock=clock)
        self._body = QPlainTextEdit(self)
        self._body.setReadOnly(True)
        self._body.setUndoRedoEnabled(False)
        self._body.setTabChangesFocus(True)
        self._body.installEventFilter(self)
        self._sync_body()

    def _validate_config(self, options):
        _zone(options["time_zone"])

    def _identifiers(self):
        seen = {}
        now = self._now()
        for i, row in enumerate(sequence(self._value("messages", trusted=True))):
            if not isinstance(row, Mapping):
                continue
            fields = ("station", "category", "serial", "at")
            identity = tuple(member(row.get(f), "datetime" if f == "at" else "str",
                                    now, trusted=True)[0] for f in fields)
            rank = seen.get(identity, 0)
            seen[identity] = rank+1
            yield (*identity, rank), i

    def _ordered(self):
        if not self._config["unread_first"]:
            return tuple(self._index)
        return tuple(sorted(self._index, key=lambda k: self._at(k, "read", "bool")[0] is not False))

    def _configured(self, previous):
        self._sync_body()
        self._accessible()

    def _changed(self, previous):
        old = self._selected
        super()._changed(previous)
        if old not in self._index:
            self._selected = next(iter(self._ordered()), None)
            self._expanded = False
        self._sync_body()
        self._accessible()

    def _retranslate(self):
        super()._retranslate()
        self._sync_body()

    def _selection_changed(self, key):
        self._sync_body()

    def selected_index(self) -> int | None:
        """当前接收记录在原始 messages 数组中的下标。"""
        return self._index.get(self._selected)

    def _code(self, key):
        return "".join(v or self._text("blank") for v in key[:3])

    def _time(self, key, full=False):
        if key[3] is None:
            return self._text("missing")
        stamp = key[3].astimezone(_zone(self._config["time_zone"]))
        return stamp.strftime("%Y-%m-%d %H:%M:%S %Z" if full else "%H:%M")

    def _status(self, key):
        read, state = self._at(key, "read", "bool")
        return self._text(("navtex_read" if read else "navtex_unread") if state == "valid" else state)

    def _quality(self, key):
        value, state = self._at(key, "quality", "str")
        if state != "valid":
            return self._text(state)
        return self._text("navtex_"+value) if value in ("full", "partial") else value

    def _summary(self):
        k = self._selected
        if k is None:
            return super()._summary()
        text = self._cell(k, "body", "str")
        return " · ".join((self._code(k), self._time(k, True), self._status(k), self._quality(k), text))

    def _list_width(self):
        if self.width() < 530:
            return 0 if self._expanded else self.width()
        return min(300, round(self.width()*.4))

    def _panel(self):
        return QRectF(self.rect()).adjusted(self._list_width()+8, 6, -8, -8)

    def _boxes(self):
        keys = self._ordered()
        if not keys or not self._list_width():
            return {}
        count = max(1, (self.height()-48)//max(44, self._hit_size()))
        first = keys.index(self._selected)//count*count
        return {key: QRectF(8, 44+i*44, self._list_width()-16, 42)
                for i, key in enumerate(keys[first:first+count])}

    def _sync_body(self):
        if self._body is None:
            return
        box = self._panel()
        k = self._selected
        text = self._cell(k, "body", "str") if k is not None else ""
        if self._body.toPlainText() != text:
            self._body.setPlainText(text)
        self._body.setAccessibleName(self._text("navtex_text"))
        self._body.setGeometry(box.adjusted(0, 94, 0, 0).toRect())
        self._body.setVisible(k is not None and not box.isEmpty())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_body()

    def _step(self, delta):
        if self._index:
            keys = self._ordered()
            self._expanded = False
            self.set_selected_id(keys[(keys.index(self._selected)+delta) % len(keys)])
            self._sync_body()

    def _open(self):
        index = self.selected_index()
        if index is not None:
            self._expand(True)
            self._sync_body()
            self.message_opened.emit(index)

    def _back(self):
        self._expand(False)
        self.setFocus(Qt.BacktabFocusReason)
        self._sync_body()

    def eventFilter(self, watched, event):
        if watched is self._body and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self._back()
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Enter, Qt.Key_Return):
            if not event.isAutoRepeat():
                self._open()
        elif key == Qt.Key_Escape:
            self._back()
        elif key in (Qt.Key_PageUp, Qt.Key_PageDown) and self._body.isVisible():
            scroll = self._body.verticalScrollBar()
            scroll.setValue(scroll.value()+scroll.pageStep()*(1 if key == Qt.Key_PageDown else -1))
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for key, box in self._boxes().items():
                if box.contains(event.position()):
                    self.set_selected_id(key)
                    self._open()
                    return
            if event.position().y() <= 44:
                if not self._list_width():
                    self._back()
                elif event.position().x() < self._list_width():
                    self._step(-1 if event.position().x() < self._list_width()/2 else 1)
                return
        super(IndexedSelection, self).mousePressEvent(event)

    def _draw(self, p, area):
        if not self._index:
            state = self.quality("messages")
            label(p, area, self._text("empty" if state == "valid" else state), "text.secondary")
            return
        key = self._selected
        if width := self._list_width():
            head = QRectF(10, 4, width-20, 36)
            pos = self._ordered().index(key)+1
            label(p, head.adjusted(0, 0, -98, 0), self._name("messages"), align=Qt.AlignLeft, weight="medium")
            label(p, head, f"‹  {pos} / {len(self._index)}  ›", "text.secondary", "sm", align=Qt.AlignRight)
            for k, box in self._boxes().items():
                if k == key:
                    p.fillRect(box, ink("primary.subtle"))
                label(p, box.adjusted(8, 0, -112, 0), self._code(k), weight="semibold", align=Qt.AlignLeft)
                label(p, box.adjusted(box.width()-110, 0, -6, 0), self._status(k)+"   "+self._time(k),
                      "text.secondary", "sm", align=Qt.AlignRight)
        box = self._panel()
        if not box.isEmpty():
            row = QRectF(box.x(), box.y(), box.width(), 30)
            if not width:
                label(p, row, "‹ "+self._text("navtex_return"), "instrument.actual", align=Qt.AlignLeft)
                label(p, row.adjusted(96, 0, 0, 0), self._code(key), "text.primary", "title.sm",
                      weight="semibold", align=Qt.AlignRight)
            else:
                label(p, row, self._code(key), "text.primary", "title.sm", weight="semibold", align=Qt.AlignLeft)
            label(p, row.translated(0, 30), self._time(key, True), align=Qt.AlignLeft)
            label(p, row.translated(0, 60), self._quality(key)+"  ·  "+self._status(key),
                  "text.secondary", "sm", align=Qt.AlignLeft)


class NavigationLightStatus(RecordRows, DataInstrument):
    """船体灯位检查。实况只响应可信的 actual，指令、灯具和线路故障另列。"""

    lamp_selected = Signal(str, arguments=["lamp_id"])
    _title = "M45"
    _fields = {"lamps": "record[]"}
    _defaults = {"show_labels": True, "bow_up": True}
    _selection_signal = "lamp_selected"
    _id_column = "lamps"
    _head_height, _foot_height, _row_height = 46, 44, 46
    _compact_width = 0
    _minimum = (238, 216)
    _locations = {"mast": (0, -.46), "port": (-1, -.04), "starboard": (1, -.04), "stern": (0, .92)}

    def _loc(self, key):
        v, q = self._at(key, "location", "str")
        return v if q == "valid" else None

    def _name_for(self, key):
        loc = self._loc(key)
        return self._text("lamp_"+loc) if loc in self._locations else loc or key

    def _actual(self, key):
        value, state = self._at(key, "actual", "bool")
        return value if state == "valid" else None

    def _indication(self, key):
        actual = self._actual(key)
        if actual is not None:
            return self._text("lamp_lit" if actual else "lamp_off")
        state = self._at(key, "actual", "bool")[1]
        return self._text("lamp_pending" if state == "missing" else state)

    def _order_text(self, key):
        v, status = self._at(key, "ordered", "bool")
        return self._text("on" if v else "off") if status == "valid" else self._text(status)

    def _summary(self):
        k = self._selected
        if k is None:
            return super()._summary()
        fault = self._row_text(k, "fault", "")
        return " · ".join(filter(None, (k, self._name_for(k), self._text("lamp_order")+" "+self._order_text(k),
                                         self._text("lamp_feedback")+" "+self._indication(k), fault)))

    def _side(self):
        return min(300., self.width()*.42) if self.width() >= 504 else 0

    def _boxes(self):
        return {k: box.adjusted(self._side(), 0, 0, 0) for k, box in super()._boxes().items()}

    def _shape(self):
        return QPointF(self._side()/2, (self.height()-self._foot_height)/2), min(48, self._side()*.17), (
            self.height()-self._foot_height-48)/2

    def _lights(self):
        if not self._side():
            return {}
        center, w, h = self._shape()
        sign = 1 if self._config["bow_up"] else -1
        locations = {}
        for k in self._index:
            loc = self._loc(k)
            if loc in self._locations:
                locations[loc] = None if loc in locations else k
        return {k: center+QPointF(w*x*sign, h*y*sign)
                for loc, (x, y) in self._locations.items() if (k := locations.get(loc)) is not None}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() >= self.height()-self._foot_height:
            self._step(-1 if event.position().x() < self.width()/2 else 1)
            return
        if event.button() == Qt.LeftButton and event.position().x() < self._side():
            for k, pos in self._lights().items():
                delta = event.position()-pos
                if hypot(delta.x(), delta.y()) <= self._hit_size()/2:
                    self.set_selected_id(k)
                    break
            return
        super().mousePressEvent(event)

    def _ship(self, p):
        center, w, h = self._shape()
        sign = 1 if self._config["bow_up"] else -1
        p.setPen(pen("text.secondary", 2))
        p.setBrush(ink("bg.muted"))
        p.drawPolygon(QPolygonF([center+QPointF(x*w*sign, y*h*sign) for x,y in
                                 ((0, -1), (1, -.56), (1, 1), (-1, 1), (-1, -.56))]))
        for k, pos in self._lights().items():
            loc = self._loc(k)
            actual = self._actual(k)
            role = {"port": "danger", "starboard": "success"}.get(loc, "text.primary")
            p.setPen(pen(role, 1.5, dashed=actual is None))
            p.setBrush(ink("bg.base"))
            p.drawEllipse(disc(pos, 10))
            if actual:
                p.setBrush(ink(role))
                p.drawEllipse(disc(pos, 5))
            elif actual is None:
                label(p, disc(pos, 9), "?", "instrument.draft", "sm", weight="medium")
            if k == self._selected:
                p.setPen(pen("focus", 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(pos, 15))
            if self._config["show_labels"]:
                left = pos.x() < center.x()
                x = 4 if left else pos.x()+18
                width = pos.x()-22 if left else self._side()-x-4
                label(p, QRectF(x, pos.y()-12, width, 24), self._name_for(k), role, "sm",
                      align=Qt.AlignRight if left else Qt.AlignLeft)

    def _columns(self, p, row, values, role):
        for i, (x, w) in enumerate(((0, .39), (.39, .25), (.64, .36))):
            box = QRectF(row.x()+x*row.width(), row.top(), w*row.width(), row.height())
            label(p, box, values[i], role if i != 2 else "text.primary", "sm" if row.width()<292 else "md",
                  align=Qt.AlignLeft if not i else Qt.AlignCenter, weight="medium")

    def _draw_row(self, p, row, key, selected):
        fault = self._row_text(key, "fault", "")
        title = ("!  " if fault else "")+self._name_for(key)
        self._columns(p, row, (title, self._order_text(key), self._indication(key)),
                      "danger" if fault else "instrument.actual" if selected else "text.primary")

    def _draw(self, p, area):
        if not self._index:
            super()._draw(p, area)
            return
        if self._side():
            self._ship(p)
        gap = T("layout.inline.gap")
        row = QRectF(self._side()+gap*2, 0, area.width()-self._side()-4*gap, self._head_height)
        self._columns(p, row, (self._name("lamps"), self._text("lamp_order"), self._text("lamp_feedback")),
                      "text.secondary")
        for key, rect in self._boxes().items():
            selected = key == self._selected
            if selected:
                p.fillRect(rect, ink("primary.subtle"))
            self._draw_row(p, rect.adjusted(gap, 0, -gap, 0), key, selected)
        fault = self._row_text(self._selected, "fault", "")
        pos = self._ordered().index(self._selected)+1
        info = self._selected+"   "+(fault or self._indication(self._selected))
        label(p, QRectF(8, area.bottom()-self._foot_height, area.width()-16, self._foot_height),
              f"‹  {pos} / {len(self._index)}  ›     "+info, "danger" if fault else "text.secondary", "sm")


class DynamicPositionOffset(DataInstrument):
    """相对目标的东西、南北或船体横纵偏移。只旋转显示，不写定位目标。"""

    frame_changed = Signal(str, arguments=["frame"])
    _title = "M20"
    _fields = {"target": "point", "position": "point?", "east": "m?", "north": "m?", "radius": "m", "heading": "deg?"}
    _defaults = {"frame": "north", "show_components": True}
    _choices = {"frame": ("north", "heading")}
    _preferred = (592, 318)
    _minimum = (232, 238)

    def __init__(self, parent=None, *, clock=None):
        self._pan = QPointF()
        self._press = None
        self._reference = "north"
        super().__init__(parent, clock=clock)

    def _heading(self):
        if self._channels.readings["heading"].reference in ("", "T"):
            return self._value("heading", trusted=True)

    def display_frame(self) -> str:
        """返回实际使用的参考系。缺少真艏向时只显示北向。"""
        return self._config["frame"] if self._heading() is not None else "north"

    def _configured(self, previous):
        current = self.display_frame()
        if current != self._reference:
            self._reference = current
            self._pan = QPointF()
            self._press = None
            self._accessible()
            self.frame_changed.emit(current)

    def _changed(self, previous):
        if self.data() is None or previous is None or previous.get("target") != self.data().get("target"):
            self._pan, self._press = QPointF(), None
        self._configured(None)
        self._accessible()

    def _offset(self):
        target = self._value("target", trusted=True)
        if target is None or self._channels.readings["target"].reference not in ("", "WGS84"):
            return None
        point = self._value("position", trusted=True)
        if self.data() is not None and "position" in self.data() and (
                point is None or self._channels.readings["position"].reference not in ("", "WGS84")):
            return None
        x, y = (self._value(k, trusted=True) for k in ("east", "north"))
        if x is None or y is None:
            pair = east_north(target, point) if point is not None else None
            if pair is None:
                return None
            x, y = pair
        if self.display_frame() == "heading":
            a = radians(self._heading()%360)
            x, y = x*cos(a)-y*sin(a), x*sin(a)+y*cos(a)
        return x, y

    def _readings(self):
        offset = self._offset()
        heading = self.display_frame() == "heading"
        titles = [self._text("dp_distance"), self._text("dp_right") if heading else self._name("east"),
                  self._text("dp_forward") if heading else self._name("north")]
        if offset is None:
            return list(zip(titles, (self._text("dp_no_fix"), self._text("blank"), self._text("blank"))))
        radius = self._value("radius", trusted=True)
        distance = hypot(*offset)
        unit = " "+self._unit("radius")
        flag = "↑ " if radius and 0 < radius < distance else ""
        return list(zip(titles, [f"{flag}{distance:.1f}"+unit, *(f"{x:+.1f}"+unit for x in offset)]))

    def _summary(self):
        return " · ".join((self._text("map_"+self.display_frame()), *(a+" "+b for a, b in self._readings()),
                           self._describe("radius"), self._describe("heading")))

    def _layout(self):
        g = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(g, g, -g, -g)
        width = min(222, area.width()*.4) if self.width() >= 442 else area.width()
        return area.adjusted(0, 0, -width-g, 0), area.adjusted(area.width()-width, 0, 0, 0)

    def _tab(self):
        _, box = self._layout()
        return QRectF(box.x(), box.y(), box.width(), self._hit_size())

    def _switch(self):
        if self._heading() is not None:
            self.set_config(frame="north" if self.display_frame() == "heading" else "heading")

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Left, Qt.Key_Right):
            self._switch()
        elif event.key() == Qt.Key_Home:
            self._pan = QPointF()
            self.update()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton:
            if self._tab().contains(event.position()):
                self._switch()
                return
            if self._layout()[0].contains(event.position()):
                self._press = event.position()-self._pan
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is not None and event.buttons() & Qt.LeftButton:
            v = event.position()-self._press
            self._pan = QPointF(max(-64, min(64, v.x())), max(-64, min(64, v.y())))
            self.update()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._press = None
        super().mouseReleaseEvent(event)

    def _draw(self, p, area):
        face, box = self._layout()
        tab = self._tab()
        title = self._text("map_"+self.display_frame())
        p.fillRect(tab, ink("primary.subtle" if self._heading() is not None else "bg.muted"))
        label(p, tab, title+("  ›" if self._heading() is not None else ""), weight="medium")
        rows = self._readings()
        if not self._config["show_components"]:
            rows = rows[:1]
        rows.append((self._name("radius"), self._format("radius")))
        step = (box.height()-tab.height())/len(rows)
        for i, (name, text) in enumerate(rows):
            cell = QRectF(box.x()+4, tab.bottom()+step*i, box.width()-8, step)
            if step < 52:
                label(p, cell.adjusted(0, 0, -cell.width()*.53, 0), name, "text.secondary", "sm", align=Qt.AlignLeft)
                label(p, cell.adjusted(cell.width()*.47, 0, 0, 0), text, align=Qt.AlignRight, weight="medium")
            else:
                label(p, cell.adjusted(0, 0, 0, -step*.55), name, "text.secondary", "sm", align=Qt.AlignLeft)
                label(p, cell.adjusted(0, step*.43, 0, 0), text, "instrument.actual" if not i else "text.primary",
                      "title.sm", align=Qt.AlignLeft, weight="medium")
        if face.isEmpty():
            return
        with clipped(p, face):
            p.fillRect(face, ink("instrument.scope"))
            c = face.center()+self._pan
            r = min(face.width(), face.height())*.41
            p.setBrush(Qt.NoBrush)
            for i in range(1, 5):
                p.setPen(pen("instrument.grid"))
                p.drawEllipse(disc(c, i*r/5))
            for a in (0, 90):
                p.setPen(pen("text.secondary"))
                p.drawLine(polar(c, r+5, a), polar(c, r+5, a+180))
            p.setPen(pen("instrument.actual", 2))
            p.drawEllipse(disc(c, 6))
            radius = self._value("radius", trusted=True)
            if radius is None or radius <= 0:
                return
            p.setPen(pen("instrument.draft", 2))
            p.drawEllipse(disc(c, r))
            offset = self._offset()
            if offset is None:
                return
            distance = hypot(*offset)
            x, y = offset
            dx, dy = x/max(radius, distance)*r, -y/max(radius, distance)*r
            pos = c+QPointF(dx, dy)
            if self._config["show_components"]:
                p.setPen(pen("instrument.grid", 1, True))
                p.drawLine(pos, c+QPointF(dx, 0))
                p.drawLine(pos, c+QPointF(0, dy))
            p.setPen(pen("instrument.actual", 2))
            p.drawLine(c, pos)
            heading = self._heading()
            if heading is None:
                p.setBrush(ink("instrument.actual"))
                p.drawEllipse(disc(pos, 5))
            else:
                vessel(p, pos, 14, heading if self.display_frame() == "north" else 0)


class MooringLineLoad(RecordRows, DataInstrument):
    """按缆号关联导缆位置、张力与各自限值。失去测点不会以零代替张力。"""

    line_selected = Signal(str, arguments=["line_id"])
    _title = "M21"
    _fields = {"lines": "record[]"}
    _id_column = "lines"
    _selection_signal = "line_selected"
    _defaults = {"show_peak": True, "sort_by": "lead"}
    _choices = {"sort_by": ("lead", "id", "input")}
    _row_height = 44
    _head_height = 36
    _foot_height = 42
    _compact_width = 0
    _preferred = (705, 306)
    _minimum = (246, 224)

    def _ordered(self):
        if self._config["sort_by"] == "input":
            return tuple(self._index)
        if self._config["sort_by"] == "id":
            return tuple(sorted(self._index))
        return tuple(sorted(self._index, key=lambda k: self._row_text(k, "lead")))

    def _number(self, key, field):
        value, state = self._at(key, field, "kn_force")
        if state == "valid" and value >= 0 and (value or field != "limit"):
            return value

    def _value_text(self, key, field):
        if self._number(key, field) is not None:
            return self._cell(key, field, "kn_force")
        state = self._at(key, field, "kn_force")[1]
        return self._text(state if state != "valid" else "invalid")

    def _excess(self, key):
        actual, limit = self._number(key, "load"), self._number(key, "limit")
        return actual is not None and limit is not None and actual > limit

    def _summary(self):
        k = self._selected
        if k is None:
            return super()._summary()
        return " · ".join(filter(None, (k, self._row_text(k, "lead"), self._value_text(k, "load"),
                          self._text("line_over") if self._excess(k) else "",
                          self._text("line_limit")+" "+self._value_text(k, "limit"),
                          self._text("line_peak")+" "+self._value_text(k, "peak"))))

    def _heading(self):
        return self._name("lines")+"   ·   "+self._text("unit.kN", "kN")

    def _boxes(self):
        boxes = super()._boxes()
        if self.width() >= 570:
            for box in boxes.values():
                box.setLeft(self.width()*.29)
        return boxes

    def _ropes(self):
        boxes = self._boxes()
        if not boxes or self.width() < 570:
            return {}
        first, last = next(iter(boxes.values())), next(reversed(boxes.values()))
        top, bottom = first.y(), last.bottom()
        step = (bottom-top)/len(boxes)
        return {k: (QPointF(18, row.center().y()), QPointF(self.width()*.175,
                top+step*(i+.5)+(.16*step if i%2 == 0 else -.16*step)))
                for i, (k, row) in enumerate(boxes.items())}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for k, (a, b) in self._ropes().items():
                line = b-a
                u = QPointF.dotProduct(event.position()-a, line)/max(1., QPointF.dotProduct(line, line))
                nearest = a+line*max(0, min(1, u))
                if (nearest-event.position()).manhattanLength() <= 15:
                    self.set_selected_id(k)
                    return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        super()._draw(p, area)
        ropes = self._ropes()
        if ropes:
            boxes = self._boxes()
            y1 = next(iter(boxes.values())).top()
            y2 = next(reversed(boxes.values())).bottom()
            p.fillRect(QRectF(8, y1, 10, y2-y1), ink("border.strong"))
            x = self.width()*.175
            p.setPen(pen("text.primary", 2))
            p.setBrush(ink("bg.muted"))
            p.drawPolygon(QPolygonF([QPointF(x, y1+16), QPointF(x+24, y1), QPointF(x+48, y1+16),
                                    QPointF(x+48, y2), QPointF(x, y2)]))
            for k, (a, b) in ropes.items():
                role = "danger" if self._excess(k) else "instrument.actual" if self._selected == k else "text.secondary"
                p.setPen(pen(role, 3 if self._selected == k else 1.5, self._number(k, "load") is None))
                p.drawLine(a, b)
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(a, 4))

    def _draw_row(self, p, row, key, selected):
        excess = self._excess(key)
        role = "danger" if excess else "instrument.actual" if selected else "text.primary"
        compact = row.width() < 354
        width = row.width()
        name = key if compact else key+"   "+self._row_text(key, "lead")
        label(p, row.adjusted(0, 0, -width*.67, 0), name, role, align=Qt.AlignLeft, weight="semibold")
        value = (self._text("line_over")+"  " if excess else "")+self._value_text(key, "load")
        label(p, row.adjusted(width*(.32 if compact else .67), 0, 0, 0), value, role,
              align=Qt.AlignRight, weight="medium")
        if compact:
            return
        actual, peak, limit = (self._number(key, k) for k in ("load", "peak", "limit"))
        if limit is None:
            label(p, row.adjusted(width*.34, 0, -width*.34, 0),
                  self._text("line_limit")+" "+self._text("unknown"), "text.secondary", "sm")
            return
        bar = QRectF(row.left()+width*.35, row.center().y()-5, width*.30, 10)
        extent = max(limit*4/3, actual or 0, peak or 0)
        rail(p, bar, actual, 0, extent, limit=limit, role=role, filled=True)
        if peak is not None and self._config["show_peak"]:
            marker(p, QPointF(bar.x()+peak/extent*bar.width(), bar.center().y()-6),
                   180, 0, 6, hollow=True, role="instrument.draft" if peak > limit else "text.primary")

    def _draw_footer(self, p, box):
        key = self._selected
        field = "peak" if self._expanded else "limit"
        text = "   ·   ".join((key, self._row_text(key, "lead"),
                                 self._text("line_"+field)+"  "+self._value_text(key, field)))
        label(p, box, text, "text.secondary", "sm")


class AzimuthThruster(DeviceSelector, DataInstrument):
    """全回转推进器。实测方向与喷流语义由上游指定，不根据推力值推断方位。"""

    unit_selected = Signal(str, arguments=["unit_id"])
    _title = "M24"
    _fields = {"unit_id": "str", "location": "str", "ordered": "deg?", "actual": "deg", "thrust": "pct", "vector_kind": "str"}
    _defaults = {"reference": "bow", "show_order": True, "unit_ids": ()}
    _choices = {"reference": ("bow",)}
    _device_key, _device_list, _device_signal = "unit_id", "unit_ids", "unit_selected"
    _preferred = (590, 340)
    _minimum = (232, 238)

    def _kind(self):
        kind = self._value("vector_kind", trusted=True)
        return self._text("az_"+kind) if kind in ("jet", "thrust") else self._text("unknown")

    def _angle(self, key):
        if not self._value("unit_id", trusted=True) or key == "ordered" and not self._config["show_order"]:
            return None
        ref = self._channels.readings[key].reference
        value = self._value(key, trusted=True)
        if value is None or ref not in ("", self._config["reference"]):
            return None
        return value % 360

    def _error(self):
        actual, target = self._angle("actual"), self._angle("ordered")
        if actual is not None and target is not None:
            return delta(target, actual)

    def _angle_text(self, key):
        value = self._angle(key)
        if value is None:
            return self._text(self.quality(key) if self.quality(key) != "valid" else "ref_mismatch")
        return f"{round(value)%360:03d}"+self._unit(key)

    def _location(self):
        value = self._value("location", trusted=True)
        return self._text("station_"+value) if value in ("bow", "stern") else self._format("location")

    def _summary(self):
        return " · ".join((self._describe("unit_id"), self._location(), self._text("az_bow"),
                           self._kind(), self._angle_text("actual"), self._describe("thrust"),
                           self._angle_text("ordered") if self._config["show_order"] else "")).rstrip(" ·")

    def _draw(self, p, area):
        tab = self._device_tab(p)
        label(p, QRectF(tab.right()+4, tab.y(), self.width()-tab.right()-12, tab.height()),
              self._location()+"  ·  "+self._kind(), "text.secondary", "sm", align=Qt.AlignRight)
        area = area.adjusted(8, tab.bottom()+8, -8, -8)
        wide = area.width() > 390
        if wide:
            face, boxes, _ = split(area, 3, side=208, breakpoint=390)
            c, r = face.center(), min(face.width(), face.height())/2-6
            if r > 15:
                compass_ring(self, p, c, r, relative=True)
                actual, target = self._angle("actual"), self._angle("ordered")
                if target is not None:
                    p.setPen(pen("instrument.selected", 2))
                    p.drawLine(c, polar(c, r-18, target))
                    marker(p, c, target, r-6, 7, hollow=True)
                if self._error() is not None:
                    arc(p, c, r*.45, actual, self._error(), "text.secondary", 2)
                thrust = self._value("thrust", trusted=True)
                kind = self._value("vector_kind", trusted=True)
                if actual is not None and kind in ("jet", "thrust"):
                    if thrust is not None and 0 < thrust <= 100:
                        vector(p, c, 0, r*(.18+.50*thrust/100), actual, r)
                    elif thrust == 0:
                        p.setPen(pen("instrument.actual", 2))
                        p.drawLine(polar(c, r*.4, actual), polar(c, r*.52, actual))
                    else:
                        p.setPen(pen("text.secondary", 2, True))
                        p.drawLine(c, polar(c, r*.56, actual))
                p.setPen(pen("text.primary", 1.5))
                p.setBrush(ink("bg.muted"))
                p.drawEllipse(disc(c, 10))
        else:
            h = area.height()/3
            boxes = [QRectF(area.x(), area.y()+i*h, area.width(), h) for i in range(3)]
        if self._config["show_order"]:
            readout(self, p, boxes[0], "ordered", value=self._angle_text("ordered"),
                    caption=self._text("az_bow")+" · "+self._name("ordered"), role="instrument.selected")
        else:
            label(p, boxes[0], self._text("az_bow"), "text.secondary")
        readout(self, p, boxes[1], "actual", value=self._angle_text("actual"),
                caption=self._name("actual")+" · "+self._kind(), role="instrument.actual")
        readout(self, p, boxes[2], "thrust")


class BallastFlowDiagram(IndexedSelection, PanelInstrument):
    """舱柜、泵和阀的只读连接图。流向只取管段的有效实测值。"""

    node_selected = Signal(str, arguments=["node_id"])
    _title = "M30"
    _fields = {"nodes": "record[]", "pipes": "record[]"}
    _defaults = {"show_direction": True, "show_flow": True}
    _id_column = "nodes"
    _record_key = "id"
    _selection_signal = "node_selected"
    _preferred = (756, 320)
    _minimum = (264, 224)

    def __init__(self, parent=None, *, clock=None):
        self._pipes = ()
        self._reduced = False
        self._page = 0
        self._pulse = None
        super().__init__(parent, clock=clock)
        self._pulse = QTimer(self)
        self._pulse.setTimerType(Qt.PreciseTimer)
        self._pulse.setInterval(16)
        self._pulse.timeout.connect(self._advance)

    def set_reduced_motion(self, reduced: bool) -> None:
        """停用流向动画，保留实测箭头、设备状态和独立读数。"""
        self._check_thread()
        self._reduced = bool(reduced)
        self._schedule_flow()
        self.update()

    def _schedule_flow(self):
        if self._pulse is None:
            return
        run = (not self._reduced and self._running() and self.isEnabled() and self._config["show_direction"]
               and not self._details and any(flow for _, _, flow, _ in self._visible()[1]))
        if run and not self._pulse.isActive():
            self._pulse.start()
        elif not run:
            self._pulse.stop()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_flow()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self._schedule_flow()

    def _advance(self):
        self._schedule_flow()
        if self._pulse.isActive():
            self.update()

    def _suspend(self):
        super()._suspend()
        self._pulse.stop()

    def _restore(self):
        super()._restore()
        self._schedule_flow()

    def on_ui_deactivated(self):
        super().on_ui_deactivated()
        self._pulse.stop()

    def on_ui_activated(self):
        super().on_ui_activated()
        self._schedule_flow()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.EnabledChange:
            self._schedule_flow()

    def _configured(self, previous):
        self._schedule_flow()
        self._accessible()

    def _changed(self, previous):
        super()._changed(previous)
        pipes = []
        for row in sequence(self._value("pipes", trusted=True)):
            if not isinstance(row, Mapping):
                continue
            a, b = (member(row.get(k), "str", self._now(), trusted=True)[0] for k in ("start", "end"))
            flow, status = member(row.get("flow"), "m3_h", self._now(), trusted=True)
            if a in self._index and b in self._index and a != b:
                pipes.append((a, b, flow, status))
        self._pipes = tuple(pipes)
        self._page = min(self._page, max(0, len(self._neighbors())-1))
        self._schedule_flow()
        self._accessible()

    def _neighbors(self):
        return tuple(pipe for pipe in self._pipes if self._selected in pipe[:2])

    def _selection_changed(self, key):
        self._page = 0
        self._schedule_flow()
        self._accessible()
        super()._selection_changed(key)

    def _value_label(self, pipe):
        a, b, flow, status = pipe
        if flow is None:
            return self._text(status)
        return f"{flow:+g} "+self._text("unit.m3_h", "m³/h")

    def _summary(self):
        key = self.selected_id()
        if not key:
            return super()._summary()
        parts = [key, self._cell(key, "state", "str")]
        parts.extend(a+(" → " if q and q > 0 else " ← " if q else " — ")+b+"   "+self._value_label((a, b, q, state))
                     for a, b, q, state in self._neighbors())
        return "   ·   ".join(parts)

    def _chain(self):
        keys = tuple(self._index)
        return (len(keys) <= max(1, self.width()//100) and len(self._pipes) == len(keys)-1 and
                all((a, b) == pipe[:2] for a, b, pipe in zip(keys, keys[1:], self._pipes)))

    def _visible(self):
        if self._chain():
            return tuple(self._index), self._pipes
        linked = self._neighbors()
        if not linked:
            return (self._selected,), ()
        selected = linked[self._page%len(linked)]
        return selected[:2], (selected,)

    def _boxes(self):
        if not self._index:
            return {}
        keys, _ = self._visible()
        step = (self.width()-16)/len(keys)
        height = min(116, self.height()-130)
        return {key: QRectF(8+i*step, (self.height()-height)/2, step, height)
                for i, key in enumerate(keys)}

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape) or self._details:
            PanelInstrument.keyPressEvent(self, event)
        elif key in (Qt.Key_Right, Qt.Key_Left):
            ends = [(b if a == self._selected else a) for a, b, *_ in self._neighbors()
                    if (a == self._selected) == (key == Qt.Key_Right)]
            if ends:
                self.set_selected_id(ends[self._page%len(ends)])
            else:
                self._step(1 if key == Qt.Key_Right else -1)
        elif key in (Qt.Key_PageUp, Qt.Key_PageDown):
            self._page = (self._page+(1 if key == Qt.Key_PageDown else -1))%max(1, len(self._neighbors()))
            self._accessible()
            self.update()
        else:
            super().keyPressEvent(event)
        self._schedule_flow()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() >= self.height()-48:
            self._step(-1 if event.position().x() < self.width()/2 else 1)
            return
        super().mousePressEvent(event)

    def _pipe(self, p, pipe, boxes):
        a, b, flow, status = pipe
        start, end = boxes[a].center(), boxes[b].center()
        gap = min(24, boxes[a].width()*.20)
        start.setX(start.x()+gap)
        end.setX(end.x()-gap)
        if self._selected in (a, b):
            p.setPen(pen("instrument.selected", 10, opacity=.24))
            p.drawLine(start, end)
        role = "instrument.actual" if flow else "instrument.grid"
        p.setPen(pen(role, 2.5, flow is None))
        p.drawLine(start, end)
        if flow and self._config["show_direction"]:
            phase = .5
            if self._pulse.isActive():
                phase = .12+.76*((self._now()*.72)%1)
            if flow < 0:
                phase = 1-phase
            marker(p, start+(end-start)*phase, 270 if flow > 0 else 90, 0, 6, role=role)
        if self._config["show_flow"]:
            mid = (start+end)*.5
            width = min(138, boxes[a].width())
            label(p, QRectF(mid.x()-width/2, mid.y()-58, width, 26), self._value_label(pipe),
                  "text.primary" if flow is not None else "text.secondary", "sm", weight="medium")

    def _node(self, p, key, box):
        c = box.center()
        size = min(24, box.width()*.20)
        state, quality = self._at(key, "state", "str")
        state = state if quality == "valid" else self._text(quality)
        kind = self._cell(key, "kind", "str")
        selected = key == self._selected
        role = "instrument.selected" if selected else "text.primary"
        if selected:
            p.setPen(pen("focus", 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(c.x()-size-9, c.y()-size-7, 2*size+18, 2*size+14),
                              T("radius.md"), T("radius.md"))
        if kind == "valve":
            opened = {"open": True, "closed": False}.get(state.lower()) if quality == "valid" else None
            valve(p, c, opened, size)
        elif kind == "pump":
            p.setPen(pen(role, 2))
            p.setBrush(ink("bg.muted"))
            p.drawEllipse(disc(c, size))
            running = {"running": True, "stopped": False}.get(state.lower()) if quality == "valid" else None
            if running:
                marker(p, c+QPointF(9, 0), 270, 0, 10, role=role)
            elif running is False:
                p.fillRect(disc(c, 6), ink(role))
            else:
                label(p, disc(c, size), "?", role)
        else:
            p.setPen(pen(role, 1.5))
            p.setBrush(ink("bg.muted"))
            p.drawRoundedRect(disc(c, size), T("radius.sm"), T("radius.sm"))
            label(p, disc(c, size), self._text("ballast_tank") if kind == "tank" else kind, role, "sm")
        label(p, QRectF(box.x(), c.y()+30, box.width(), 24), key, role, weight="semibold")
        label(p, QRectF(box.x(), c.y()+52, box.width(), 21), state, "text.secondary", "sm")

    def _draw(self, p, area):
        boxes = self._boxes()
        if not boxes:
            return super()._draw(p, area)
        keys, paths = self._visible()
        for pipe in paths:
            self._pipe(p, pipe, boxes)
        for key, box in boxes.items():
            self._node(p, key, box)
        title = self._name("nodes")+"   ·   "+self._selected+"   "+self._cell(self._selected, "state", "str")
        label(p, QRectF(8, 4, area.width()-16, 32), title, weight="semibold")
        index = tuple(self._index).index(self._selected)+1
        text = f"‹  {index} / {len(self._index)}  ›   "
        linked = self._neighbors()
        if linked:
            a, b, flow, _ = linked[self._page]
            text += a+("  →  " if flow and flow > 0 else "  ←  " if flow else "   —   ")+b
            if len(linked) > 1:
                text += f"   {self._page+1} / {len(linked)}"
        else:
            text += self._text("missing")
        label(p, QRectF(4, area.bottom()-34, area.width()-8, 32), text, "text.secondary", "sm")


class WaveConditions(DataInstrument):
    """同时展示波高、峰值周期与波向。波峰线垂直于传播方向。"""

    observation_inspected = Signal(str, arguments=["direction"])
    _title = "M35"
    _fields = {"height": "m", "period": "s?", "angle": "deg?", "direction": "str", "ref": "str", "observed_at": "datetime"}
    _defaults = {"show_crests": True, "time_zone": "UTC"}
    _minimum = (238, 222)
    _preferred = (620, 334)

    def _validate_config(self, candidate):
        _zone(candidate["time_zone"])

    def _direction(self):
        choice = self._value("direction", trusted=True)
        return choice if choice in ("from", "to") else ""

    def _bearing(self):
        angle = self._value("angle", trusted=True)
        ref = self._value("ref", trusted=True)
        if (angle is not None and self._direction() and ref in ("T", "M")
                and self._channels.readings["angle"].reference in ("", ref)):
            return angle % 360

    def _format(self, field):
        if field == "direction":
            return self._text("wave_"+self._direction()) if self._direction() else self._text("unknown")
        if field == "angle":
            angle = self._bearing()
            if angle is None:
                return self._text(self.quality("angle") if self.quality("angle") != "valid" else "ref_mismatch")
            return f"{round(angle)%360:03d}"+self._unit(field)+" "+self._value("ref")
        if field == "observed_at" and (stamp := self._value(field)) is not None:
            return stamp.astimezone(_zone(self._config["time_zone"])).strftime("%H:%M:%S %Z")
        return super()._format(field)

    def _parts(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        if area.width() >= 404:
            return split(area, 4, side=212, breakpoint=404)
        return area, [QRectF(area.x(), area.y()+area.height()*i/4, area.width(), area.height()/4)
                      for i in range(4)], False

    def _inspect(self):
        self._details = True
        self._detail_index = tuple(self._fields).index("direction")
        self.update()
        self.observation_inspected.emit(self._direction())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._parts()[0].contains(event.position()):
            if self._details:
                self._details = False
                self.update()
            else:
                self._inspect()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Enter, Qt.Key_Return) and not self._details and not event.isAutoRepeat():
            self._inspect()
        else:
            super().keyPressEvent(event)

    def _draw(self, p, area):
        face, cells, wide = self._parts()
        if wide:
            c, r = face.center(), min(face.width(), face.height())/2-5
            compass_ring(self, p, c, r)
            angle = self._bearing()
            if angle is not None:
                if self._config["show_crests"]:
                    p.setPen(pen("instrument.selected", max(2., r*.019)))
                    for i in range(-2, 3):
                        origin = polar(c, r*.18*i, angle)
                        p.drawLine(polar(origin, .32*r, angle-90), polar(origin, .32*r, angle+90))
                sign = 1 if self._direction() == "to" else -1
                vector(p, c, -.54*r*sign, .58*r*sign, angle, r)
                marker(p, c, angle, r-3, 6, role="instrument.actual")
        for cell, field in zip(cells, ("height", "period", "angle", "observed_at")):
            readout(self, p, cell, field, wide=wide,
                    caption=self._format("direction") if field == "angle" else None,
                    role="instrument.actual" if field == "height" else "text.primary")


class SailingLaylines(DataLayer):
    """海图上的受风舷预测。仅显示宿主给出的路径，独立保留已配准的目标。"""

    tack_selected = Signal(str, arguments=["side"])
    _title = "M37"
    _hosts = ("R14",)
    _fields = {"target": "point", "port": "point[]", "starboard": "point[]", "port_at": "datetime?", "starboard_at": "datetime?", "model_at": "datetime"}
    _defaults = {"show_tacks": True, "time_zone": "UTC"}

    def __init__(self):
        self._selected = None
        super().__init__()

    def _validate_config(self, options):
        _zone(options["time_zone"])

    def _deselect(self):
        self._selected = None

    def _changed(self):
        if self._selected not in self._paths():
            self._deselect()

    def _target(self):
        if self._channels.readings["target"].reference in ("", "WGS84"):
            return self._value("target")

    def _paths(self):
        target = self._target()
        if not target or not self._value("model_at"):
            return {}
        paths = {}
        for side in ("port", "starboard"):
            if self._channels.readings[side].reference not in ("", "WGS84"):
                continue
            points = []
            for item in sequence(self._value(side)):
                pt, _ = member(item, "point", self._now(), trusted=True)
                if pt is None or getattr(item, "reference", "") not in ("", "WGS84"):
                    points.clear()
                    break
                if not points or points[-1] != pt:
                    points.append(pt)
            if points and points[-1] != target:
                points.append(target)
            if len(points) >= 2:
                paths[side] = tuple(points)
        return paths

    def _geometry(self):
        host = self._host()
        if not host or not host.map_transform() or not self._target():
            return None, {}
        target = host.project(self._target())
        lines = {}
        if target is not None:
            for side, path in self._paths().items():
                points = tuple(host.project(pt) for pt in path)
                if all(pt is not None for pt in points):
                    lines[side] = points
        return target, lines

    def _name(self, key):
        return self._text(key, self._text("M37."+key))

    def _when(self, key):
        stamp = self._value(key)
        if not stamp:
            return self._text(self.quality(key))
        return stamp.astimezone(_zone(self._config["time_zone"])).strftime("%H:%M %Z")

    def _side_text(self, side):
        name = self._name(side)
        return name+"  "+self._when(side+"_at") if self._config["show_tacks"] else name

    def _summary(self):
        parts = [self._name("model_at")+"  "+self._when("model_at")]
        if self._target():
            parts.insert(0, self._name("target")+"  "+" ".join(coordinates(self, self._target(), "dd")))
        paths = self._paths()
        if self._selected in paths:
            parts.append(self._side_text(self._selected))
        else:
            parts.extend(self._side_text(side) for side in paths)
        return "  ·  ".join(parts)

    def _select(self, side):
        self._selected = side
        self._update()
        self.tack_selected.emit(side)

    def _input(self, event):
        if event.type() not in (QEvent.KeyPress, QEvent.MouseButtonPress):
            return False
        _, lines = self._geometry()
        if not lines:
            return False
        if event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape and self._selected is not None:
                self._deselect()
                self._update()
                return True
            side = {Qt.Key_Left: "port", Qt.Key_Right: "starboard"}.get(event.key())
            if side in lines and event.modifiers() == Qt.NoModifier:
                self._select(side)
                return True
        elif event.button() == Qt.LeftButton:
            distances = [(segment_distance(event.position(), a, b), side)
                         for side, pts in self._shown(lines) for a, b in zip(pts, pts[1:])]
            distance, side = min(distances)
            if distance <= self._host()._hit_size()/2:
                self._select(side)
                return True
            self._deselect()
            self._update()
        return False

    def _shown(self, lines):
        if self._host().width() < 390 and self._selected in lines:
            return ((self._selected, lines[self._selected]),)
        return tuple(lines.items())

    def _paint(self, p):
        target, lines = self._geometry()
        if target is None:
            return
        face = self._host()._face()
        for side, points in self._shown(lines):
            role = "danger" if side == "port" else "success"
            selected = self._selected == side
            for i, (a, b) in enumerate(zip(points, points[1:])):
                p.setPen(pen(role, 4 if selected else 2, i < len(points)-2))
                p.drawLine(a, b)
            turn = points[-2]
            if self._config["show_tacks"]:
                p.setPen(pen(role, 2))
                p.setBrush(ink("bg.base"))
                p.drawPolygon(QPolygonF([polar(turn, 10 if selected else 7, a) for a in (0, 90, 180, 270)]))
            if face.width() >= 380:
                w = min(174, face.width()/2-8)
                x = turn.x()-w-14 if side == "port" else turn.x()+14
                box = QRectF(max(face.x(), min(face.right()-w, x)), turn.y()-12, w, 24)
                if face.contains(box):
                    p.fillRect(box, ink("bg.elevated", .96))
                    label(p, box, self._side_text(side), role, "sm", weight="semibold")
        p.setPen(pen("text.primary", 2))
        p.setBrush(ink("bg.base"))
        p.drawEllipse(disc(target, 6))
        high = target.y() < face.top()+64
        pole = QPointF(1, 0) if high else QPointF(0, -1)
        flag = QPointF(0, 1) if high else QPointF(1, 0)
        p.drawLine(target+pole*6, target+pole*30)
        p.setBrush(ink("text.primary"))
        p.drawPolygon(QPolygonF([target+pole*y+flag*x for x, y in ((0, 30), (16, 25), (0, 20))]))
        y = face.top()+4 if target.y() > face.top()+38 else face.bottom()-64
        box = QRectF(face.x()+56, y, face.width()-60, 26)
        p.fillRect(box, ink("bg.elevated", .96))
        names = [self._side_text(side) for side, _ in self._shown(lines)
                 if side == self._selected or face.width() < 380 and self._selected not in lines]
        if not names or face.width() > 430:
            names.append(self._name("model_at")+"  "+self._when("model_at"))
        label(p, box, "   ·   ".join(names), "text.primary", "sm", weight="medium")


class SailingPolar(DataInstrument):
    """按有符号真风角绘制左右舷独立极图。参考点、实测值和外部目标互相独立。"""

    angle_selected = Signal(float, arguments=["angle"])
    _title = "M38"
    _fields = {"version": "str", "tws": "kt", "twa": "deg", "actual": "kt", "target": "kt?", "curve": "record[]"}
    _defaults = {"max_kn": 10, "rings": 4}
    _limits = {"max_kn": (.01, 10000), "rings": (1, 12)}
    _preferred = (635, 360)
    _minimum = (236, 226)

    def __init__(self, parent=None, *, clock=None):
        self._points = {}
        self._segments = ()
        self._selected = None
        super().__init__(parent, clock=clock)

    def _validate_config(self, candidate):
        if type(candidate["rings"]) is not int:
            raise ValueError("环数应为整数")

    def _changed(self, previous):
        ring = {}
        split_at = set()
        for row in sequence(self._value("curve", trusted=True)):
            if not isinstance(row, Mapping):
                continue
            angle = member(row.get("angle"), "deg", self._now(), trusted=True)[0]
            speed = member(row.get("speed"), "kt", self._now(), trusted=True)[0]
            if angle is None or not -180 <= angle <= 180:
                continue
            if angle in ring or speed is None or speed < 0:
                split_at.add(angle)
            else:
                ring[angle] = speed
        keys = sorted(set(ring) | split_at)
        self._points = {a: ring[a] for a in keys if a not in split_at}
        self._segments = tuple((a, b) for a, b in zip(keys, keys[1:])
                               if a in self._points and b in self._points and not a < 0 < b)
        if self._selected not in self._points:
            self._selected = None
        self._accessible()

    def _angle(self):
        angle = self._value("twa", trusted=True)
        if angle is not None and -180 <= angle <= 180:
            return angle

    def _speed(self, field):
        value = self._value(field, trusted=True)
        if value is None or value < 0:
            return None
        if field == "target":
            angle = self._angle()
            if (angle is None or not self._value("version", trusted=True)
                    or angle not in self._points and not any(a < angle < b for a, b in self._segments)):
                return None
        return value

    def _format(self, field):
        if field == "twa" and self._angle() is None:
            return self._text("out_of_range" if self.quality(field) == "valid" else self.quality(field))
        if field in ("target", "actual", "tws"):
            speed = self._speed(field)
            if speed is None:
                if self.quality(field) not in ("valid", "missing"):
                    return self._text(self.quality(field))
                return self._text("polar_none" if field == "target" else "invalid")
            return f"{speed:g} "+self._unit(field)
        return super()._format(field)

    def _inspection(self):
        if self._selected is None:
            return self._format("version")+"   ·   "+self._text("range")+"  "+str(self._config["max_kn"])+" "+self._unit("actual")
        return (self._text("polar_sample")+f"  {self._selected:+g}"+self._unit("twa")+
                f"   ·   {self._points[self._selected]:g} "+self._unit("actual"))

    def _summary(self):
        return "   ·   ".join([self._inspection(), *(self._describe(k) for k in ("tws", "twa", "actual", "target"))])

    def _layout_chart(self):
        area = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        if area.width() >= 436:
            face, cells, _ = split(area, 4, side=188, breakpoint=436)
            plot = face.adjusted(0, 28, 0, 0)
            return face, cells, (plot.center(), min(plot.width()-86, plot.height()-44)/2)
        rows = area.adjusted(0, 30, 0, 0)
        h = rows.height()/4
        return area, [QRectF(rows.x(), rows.y()+i*h, rows.width(), h) for i in range(4)], None

    def _select(self, angle):
        self._selected = angle
        self._accessible()
        self.update()
        if angle is not None:
            self.angle_selected.emit(float(angle))

    def _point(self, center, radius, angle, speed):
        return polar(center, radius*min(1, speed/self._config["max_kn"]), angle)

    def mousePressEvent(self, event):
        _, _, chart = self._layout_chart()
        if event.button() == Qt.LeftButton and chart and self._points and not self._details:
            def distance(a):
                d = self._point(*chart, a, self._points[a])-event.position()
                return hypot(d.x(), d.y())
            best = min(self._points, key=distance)
            if distance(best) <= self._hit_size()/2:
                self._select(best)
                return
            angle, _ = bearing_distance(chart[0], event.position())
            angle = angle if angle <= 180 else angle-360
            for a, b in self._segments:
                if a <= angle <= b:
                    start, end = (self._point(*chart, x, self._points[x]) for x in (a, b))
                    if segment_distance(event.position(), start, end) <= self._hit_size()/2:
                        self._select(min((a, b), key=distance))
                        return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self._selected is not None and not self._details:
            return self._select(None)
        if event.key() in (Qt.Key_Left, Qt.Key_Right) and self._points and not self._details:
            angles = tuple(self._points)
            if self._selected is None:
                return self._select(min(angles, key=lambda a: abs(a-(self._angle() or 0))))
            step = 1 if event.key() == Qt.Key_Right else -1
            return self._select(angles[(angles.index(self._selected)+step)%len(angles)])
        super().keyPressEvent(event)

    def _plot(self, p, c, r):
        p.setPen(pen("instrument.grid", opacity=.65))
        p.setBrush(Qt.NoBrush)
        rings = self._config["rings"]
        for i in range(1, rings+1):
            p.drawEllipse(disc(c, r*i/rings))
        for a in range(0, 360, 30):
            p.setPen(pen("instrument.grid", opacity=.65))
            p.drawLine(c, polar(c, r, a))
            if a % 90 == 0:
                center = polar(c, r+(23 if a%180 else 11), a)
                value = (f"{a:g}" if a in (0, 180) else "+90" if a == 90 else "−90")
                label(p, QRectF(center.x()-22, center.y()-10, 44, 20), value+self._unit("twa"), "text.secondary", "sm")
        pts = {a: self._point(c, r, a, v) for a, v in self._points.items()}
        p.setPen(pen("instrument.selected", 2))
        for a, b in self._segments:
            p.drawLine(pts[a], pts[b])
        for a, pt in pts.items():
            if self._points[a] > self._config["max_kn"]:
                marker(p, pt, a+180, 0, 4, role="instrument.draft")
                p.setPen(pen("instrument.selected", 2))
            else:
                p.drawPoint(pt)
        angle = self._angle()
        if angle is not None:
            p.setPen(pen("instrument.actual", 1.5))
            p.drawLine(c, polar(c, r, angle))
            for key, role in (("target", "instrument.selected"), ("actual", "instrument.actual")):
                speed = self._speed(key)
                if speed is None:
                    continue
                pt = self._point(c, r, angle, speed)
                p.setPen(pen(role, 2.4))
                p.setBrush(ink("bg.base"))
                if key == "target":
                    p.drawPolygon(QPolygonF([polar(pt, 8, a) for a in (0, 90, 180, 270)]))
                else:
                    p.drawEllipse(disc(pt, 5))
                if speed > self._config["max_kn"]:
                    marker(p, c, angle, r+6, 4, role="instrument.draft")
        if self._selected in pts:
            p.setPen(pen("focus", 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(disc(pts[self._selected], 11))

    def _draw(self, p, area):
        face, cells, chart = self._layout_chart()
        label(p, QRectF(face.x(), face.y(), face.width(), 26), self._inspection(),
              "focus" if self._selected is not None else "text.secondary", "sm", weight="medium")
        if chart:
            self._plot(p, *chart)
        for cell, field in zip(cells, ("tws", "twa", "target", "actual")):
            role = {"actual": "instrument.actual", "target": "instrument.selected"}.get(field, "text.primary")
            if field == "target" and self.quality(field) == "missing":
                label(p, cell, self._text("polar_none"), "text.secondary")
            else:
                readout(self, p, cell, field, wide=bool(chart), role=role)


class RaceStartLine(DataInstrument):
    """只读起航线。倒计时只用宿主的时钟，交点与时间差只用外部预测。"""

    end_selected = Signal(str, arguments=["side"])
    _title = "M39"
    _fields = {"port_end": "point?", "starboard_end": "point?", "bow": "point", "crossing": "point?", "start": "datetime", "now": "datetime", "delta": "s?"}
    _defaults = {"positive": "late", "show_crossing": True}
    _choices = {"positive": ("early", "late")}
    _preferred = (636, 328)
    _minimum = (250, 220)

    def __init__(self, parent=None, *, clock=None):
        self._selection = None
        super().__init__(parent, clock=clock)

    def _position(self, key):
        if self._channels.readings[key].reference in ("", "WGS84"):
            return self._value(key, trusted=True)

    def _line(self):
        a, b = self._position("port_end"), self._position("starboard_end")
        return bool(a and b and (offset := east_north(a, b)) and hypot(*offset) > 1.e-3)

    def _prediction(self):
        return self._line() and self._position("bow") is not None

    def _remaining(self):
        start, now = (self._value(k, trusted=True) for k in ("start", "now"))
        if start and now:
            return (start.astimezone(timezone.utc)-now.astimezone(timezone.utc)).total_seconds()

    def _late(self):
        value = self._value("delta", trusted=True)
        if value is not None and self._prediction():
            return value if self._config["positive"] == "late" else -value

    def _timer(self, seconds):
        if seconds is None:
            return self._text("blank")
        m, s = divmod(round(abs(seconds)), 60)
        return ("−" if seconds < 0 else "")+f"{m:02d}:{s:02d}"

    def _values(self):
        late, remain = self._late(), self._remaining()
        eta = remain+late if late is not None and remain is not None else None
        if late is None:
            title = self._name("delta")
            diff = self._text("race_no_line" if not self._line() else "missing")
        else:
            title = self._text("race_early" if late < 0 else "race_late" if late else "race_exact")
            diff = f"{abs(late):g} "+self._unit("delta")
        return ((self._text("race_count"), self._timer(remain)), (self._text("race_eta"), self._timer(eta)),
                (title, diff))

    def _selection_text(self):
        key = self._selection
        if not key:
            return ""
        pos = self._position(key)
        if key == "crossing" and (not self._prediction() or not self._config["show_crossing"]):
            pos = None
        return self._name(key)+"  "+("   ".join(coordinates(self, pos, "dd")) if pos else self._text("missing"))

    def _summary(self):
        return "  ·  ".join([" ".join(row) for row in self._values()]+[self._selection_text()]).rstrip(" ·")

    def _configured(self, previous):
        if not self._config["show_crossing"] and self._selection == "crossing":
            self._selection = None
        self._accessible()

    def _changed(self, previous):
        self._accessible()

    def _select(self, key):
        self._selection = key
        self._accessible()
        self.update()
        if key in ("port_end", "starboard_end"):
            self.end_selected.emit(key.removesuffix("_end"))

    def _layout_line(self):
        area = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        if self._selection:
            area.adjust(0, 0, 0, -30)
        if area.width() >= 440:
            return split(area, 3, side=190, breakpoint=440)
        row = area.height()/3
        return area, [QRectF(area.x(), area.y()+i*row, area.width(), row) for i in range(3)], False

    def _positions(self):
        face, _, wide = self._layout_line()
        if not wide:
            return {}
        points = {k: pt for k in ("port_end", "starboard_end", "bow") if (pt := self._position(k))}
        if not points:
            return {}
        if self._config["show_crossing"] and self._prediction() and (cross := self._position("crossing")):
            points["crossing"] = cross
        origin = next(iter(points.values()))
        offsets = {key: xy for key, pt in points.items() if (xy := east_north(origin, pt)) is not None}
        x, y = zip(*offsets.values())
        bounds = face.adjusted(48, 42, -48, -38)
        scale = min(bounds.width()/max(.01, max(x)-min(x)), bounds.height()/max(.01, max(y)-min(y)))
        center = bounds.center()-QPointF(max(x)+min(x), -max(y)-min(y))*(scale/2)
        return {k: center+QPointF(east, -north)*scale for k, (east, north) in offsets.items()}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for key, pt in self._positions().items():
                offset = pt-event.position()
                if key != "bow" and abs(offset.x()) <= self._hit_size()/2 and -16 <= offset.y() <= 32:
                    self._select(key)
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Right, Qt.Key_Left):
            self._select("port_end" if key == Qt.Key_Left else "starboard_end")
        elif key in (Qt.Key_Return, Qt.Key_Enter) and self._config["show_crossing"]:
            self._select(None if self._selection == "crossing" else "crossing")
        elif key == Qt.Key_Escape:
            self._select(None)
        else:
            super().keyPressEvent(event)

    def _plot(self, p, face):
        points = self._positions()
        if not points:
            return label(p, face, self._text("empty"), "text.secondary")
        if self._line():
            p.setPen(pen("instrument.draft", 3))
            p.drawLine(points["port_end"], points["starboard_end"])
        cross, bow = points.get("crossing"), points.get("bow")
        if cross is not None and bow is not None:
            p.setPen(pen("instrument.actual", 2, True))
            p.drawLine(bow, cross)
            p.setPen(pen("instrument.actual", 2))
            p.setBrush(ink("bg.base"))
            p.drawPolygon(QPolygonF([polar(cross, 8, a) for a in (0, 90, 180, 270)]))
        for key, pos in points.items():
            if key in ("port_end", "starboard_end"):
                direction = 1 if key == "port_end" else -1
                p.setPen(pen("instrument.draft", 2))
                p.setBrush(ink("instrument.draft"))
                p.drawLine(pos, pos-QPointF(0, 32))
                p.drawPolygon(QPolygonF([pos+QPointF(x*direction, y) for x, y in ((0, -32), (20, -26), (0, -20))]))
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(pos, 6))
            elif key == "bow":
                p.setPen(pen("text.primary", 2))
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(pos, 7))
                p.drawEllipse(disc(pos, 2))
            if key == self._selection:
                p.setBrush(Qt.NoBrush)
                p.setPen(pen("focus", 2))
                p.drawEllipse(disc(pos, 14))
            rect = QRectF(pos.x()-46, pos.y()+12, 92, 22)
            if key == "crossing" and bow is not None:
                rect.translate(42 if bow.x() < pos.x() else -42, 0)
                rect.moveLeft(max(face.left(), min(rect.x(), face.right()-rect.width())))
            label(p, rect, self._name(key), "instrument.actual" if key == "crossing" else "text.primary",
                  "sm", weight="medium")

    def _draw(self, p, area):
        face, cells, wide = self._layout_line()
        if wide:
            self._plot(p, face)
        for i, (cell, (title, value)) in enumerate(zip(cells, self._values())):
            h = min(66, cell.height())
            top = QRectF(cell.x(), cell.center().y()-h/2, cell.width(), h*.4)
            label(p, top, title, "text.secondary", "sm", weight="medium")
            label(p, QRectF(top.x(), top.bottom(), top.width(), h*.6), value,
                  ("text.primary", "instrument.actual", "instrument.draft")[i],
                  "display" if wide and h >= 56 else "title.md", weight="semibold")
        if self._selection:
            label(p, QRectF(4, area.bottom()-36, area.width()-8, 30), self._selection_text(), "focus", "sm")


class WindShiftHistory(SampleCurve, DataInstrument):
    """风向与基准分别跨北展开。回看以 UTC 样本时刻定位，仍接受后续整批读数。"""

    sample_selected = Signal(int, arguments=["index"])
    _title = "M40"
    _fields = {"samples": "record[]", "ref": "str"}
    _defaults = {"window_min": 15, "show_tacks": True}
    _limits = {"window_min": (.001, 1440*31)}
    _track = False
    _minimum = (268, 224)
    _preferred = (680, 320)

    def __init__(self, parent=None, *, clock=None):
        self._all = {}
        self._pinned = None
        super().__init__(parent, clock=clock)

    def _validate_config(self, options):
        pass

    def _configured(self, previous):
        self._window()

    def _changed(self, previous):
        ref = self._value("ref", trusted=True)
        if ref != self._identity:
            self._pinned = None
        self._identity = ref
        rows = {}
        now = self._now()
        last = wind = base = None
        for i, row in enumerate(sequence(self._value("samples", trusted=True))):
            if not isinstance(row, Mapping):
                continue
            at = member(row.get("at"), "datetime", now, trusted=True)[0]
            if at is None:
                continue
            stamp = at.astimezone(timezone.utc)
            if last is not None and stamp <= last:
                continue
            last = stamp

            def angle(field, prior):
                item = row.get(field)
                value = member(item, "deg", now, trusted=True)[0]
                if ref in ("T", "M") and value is not None and getattr(item, "reference", "") in ("", ref):
                    return value % 360 if prior is None else prior+delta(value, prior)

            w = angle("wind", wind if wind is not None else base)
            b = angle("baseline", base if base is not None else w)
            wind = w if w is not None else wind
            base = b if b is not None else base
            side = member(row.get("tack"), "str", now, trusted=True)[0]
            rows[i] = (stamp.timestamp(), w, b, stamp, side if side in ("port", "starboard") else None)
        self._all = rows
        self._window()

    def _window(self):
        self._selected = next((i for i, row in self._all.items() if row[3] == self._pinned), None)
        if self._selected is None:
            self._pinned = None
            self._selected = next(reversed(self._all), None)
        self._points = {}
        if self._all:
            span = self._config["window_min"]*60
            start = min(self._all[self._selected][0], self._all[next(reversed(self._all))][0]-span)
            self._points = {i: row for i, row in self._all.items()
                            if start <= row[0] <= start+span or i == self._selected}
        self._accessible()

    def _choose(self, index, live=False):
        if index not in self._all:
            return
        stamp = None if live else self._all[index][3]
        if stamp == self._pinned:
            return
        self._pinned = stamp
        self._window()
        self.update()
        self.sample_selected.emit(index)

    def keyPressEvent(self, event):
        key = event.key()
        if self._all and not self._details and key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End):
            keys = tuple(self._all)
            i = keys.index(self._selected)
            if key == Qt.Key_End:
                self._choose(keys[-1], live=True)
            elif key == Qt.Key_Home:
                self._choose(keys[0])
            else:
                self._choose(keys[max(0, min(len(keys)-1, i+(1 if key == Qt.Key_Right else -1)))])
            return
        super().keyPressEvent(event)

    def _plot(self):
        return QRectF(self.rect()).adjusted(50, 54, -26, -108 if self._config["show_tacks"] else -78)

    def _difference(self):
        if self._selected in self._all:
            _, w, b, _, _ = self._all[self._selected]
            if w is not None and b is not None:
                return delta(w, b)

    def _degree(self, value):
        return (f"{round(value)%360:03d}"+self._text("unit.deg", "°")
                if value is not None else self._text("blank"))

    def _changes(self):
        prior = None
        for i, row in self._points.items():
            if (prior is not None and i == prior+1 and row[4] and self._points[prior][4]
                    and row[4] != self._points[prior][4]):
                yield i
            prior = i

    def _side(self, row):
        return self._text("M37."+row[4]) if row[4] else self._text("unknown")

    def _legend(self):
        ref = self._identity if self._identity in ("T", "M") else self._text("ref_mismatch")
        return self._text("shift_direction")+" "+ref, self._text("shift_baseline")

    def _sample_text(self):
        if self._selected is None:
            return self._text("empty" if self.quality("samples") == "valid" else self.quality("samples"))
        row = self._all[self._selected]
        diff = self._difference()
        text = self._text("blank") if diff is None else f"{diff:+.1f}"+self._text("unit.deg", "°")
        return "   ·   ".join((row[3].strftime("%H:%M:%S"), text, self._side(row)))

    def _summary(self):
        if self._selected is None:
            return self._sample_text()
        row = self._all[self._selected]
        a, b = self._legend()
        return "  ·  ".join((a+" "+self._degree(row[1]), b+" "+self._degree(row[2]), self._sample_text()))

    def _tacks(self, p, box):
        changes = set(self._changes())
        start = None
        for i, row in self._points.items():
            if start is not None and (i != last+1 or row[4] != self._points[start][4]):
                self._band(p, box, start, row[0] if i == last+1 else self._points[last][0])
                start = None
            if start is None:
                start = i
            last = i
            if i in changes:
                x = self._x(row[0])
                p.setPen(pen("text.secondary", dashed=True))
                p.drawLine(QPointF(x, box.y()), QPointF(x, box.bottom()))
                marker(p, QPointF(x, box.y()-8), 0, -4, 4, hollow=True, role="text.primary")
        if start is not None:
            self._band(p, box, start, self._points[last][0])

    def _band(self, p, box, start, end):
        row = self._points[start]
        x = self._x(row[0])
        color = {"port": "danger", "starboard": "success"}.get(row[4], "text.secondary")
        bar = QRectF(x, box.bottom()+10, self._x(end)-x, 24)
        p.fillRect(bar, ink(color, .15))
        if bar.width() >= 52:
            label(p, bar, self._side(row), color, "sm", weight="medium")

    def _draw(self, p, area):
        if not self._points:
            label(p, area, self._sample_text(), "text.secondary")
            return
        a, b = self._legend()
        rows = tuple(self._points.values())
        box = self._plot()
        for i, role in enumerate(("instrument.actual", "instrument.selected")):
            value = self._all[self._selected][i+1]
            label(p, QRectF(6+i*area.width()*.34, 1, area.width()*.34, 30),
                  (a, b)[i]+"  "+self._degree(value), role, "sm", weight="semibold")
        live = self._text("shift_review" if self._pinned else "shift_latest")
        label(p, QRectF(area.width()*.7, 1, area.width()*.28, 30), live+"  "+self._text("unit.utc", "UTC"),
              "text.secondary", "sm", align=Qt.AlignRight)
        values = [v for row in rows for v in row[1:3] if v is not None]
        low, high = (min(values)-1, max(values)+1) if values else (-1, 1)

        def y(v):
            return box.bottom()-box.height()*(v-low)/(high-low)

        count = 4 if box.height() > 132 else 2
        for i in range(count+1):
            value = low+(high-low)*i/count
            p.setPen(pen("instrument.grid", dashed=True, opacity=.52))
            p.drawLine(QPointF(box.x(), y(value)), QPointF(box.right(), y(value)))
            label(p, QRectF(2, y(value)-11, box.x()-8, 22), self._degree(value), "text.secondary", "sm")
        if self._config["show_tacks"]:
            self._tacks(p, box)
        for column, role in ((2, "instrument.selected"), (1, "instrument.actual")):
            p.setPen(pen(role, 2.5 if column == 1 else 1.5))
            prior = point = None
            for i, row in self._points.items():
                if row[column] is None:
                    prior = None
                    continue
                pt = QPointF(self._x(row[0]), y(row[column]))
                if prior is not None and i == prior+1:
                    p.drawLine(point, pt)
                p.drawPoint(pt)
                prior, point = i, pt
        for row in (rows[0], rows[-1]) if len(rows) > 1 else rows:
            label(p, QRectF(self._x(row[0])-25, box.bottom()+(36 if self._config["show_tacks"] else 8), 50, 22),
                  row[3].strftime("%H:%M"), "text.secondary", "sm")
        current = self._points[self._selected]
        x = self._x(current[0])
        p.setPen(pen("text.primary", 1.5))
        p.drawLine(QPointF(x, box.y()), QPointF(x, box.bottom()))
        if current[1] is not None:
            p.setBrush(ink("bg.base"))
            p.drawEllipse(disc(QPointF(x, y(current[1])), 4))
        if self._config["show_tacks"]:
            last = next((i for i in reversed(tuple(self._changes())) if i <= self._selected), None)
            if last is not None and box.width() >= 176:
                event = self._text("shift_tack")+"  "+self._points[last][3].strftime("%H:%M")
                label(p, QRectF(box.x()+28, box.bottom()+36, box.width()-56, 22), event, "text.secondary", "sm")
        label(p, QRectF(4, area.bottom()-44, area.width()-8, 38), self._sample_text(), weight="semibold")


class DscCallLog(RecordRows, DataInstrument):
    """数字选择性呼叫收件记录。保留台号字符串，浏览和展开均无应答操作。"""

    call_selected = Signal(int, arguments=["index"])
    _title = "M44"
    _fields = {"calls": "record[]"}
    _defaults = {"time_zone": "UTC", "sort": "newest"}
    _choices = {"sort": ("newest", "oldest", "input")}
    _id_column, _record_key = "calls", "mmsi"
    _preferred, _minimum = (642, 302), (260, 226)
    _head_height = 44

    def _validate_config(self, options):
        _zone(options["time_zone"])

    def _identifiers(self):
        seen = {}
        now = self._now()
        for i, row in enumerate(sequence(self._value("calls", trusted=True))):
            if not isinstance(row, Mapping):
                continue
            subject = tuple(member(row.get(k), "datetime" if k == "at" else "str", now, trusted=True)[0]
                            for k in ("mmsi", "kind", "at"))
            rank = seen.get(subject, 0)
            seen[subject] = rank+1
            yield (*subject, rank), i

    def _ordered(self):
        if self._config["sort"] == "input":
            return tuple(self._index)
        keys = [key for key in self._index if key[2] is not None]
        keys.sort(key=lambda key: key[2].astimezone(timezone.utc), reverse=self._config["sort"] == "newest")
        return (*keys, *(key for key in self._index if key[2] is None))

    def _changed(self, previous):
        super()._changed(previous)
        self._accessible()

    def selected_index(self) -> int | None:
        """当前呼叫在原始 calls 数组中的下标。"""
        return self._index.get(self._selected)

    def _selection_changed(self, key):
        self.call_selected.emit(self._index[key])

    def _time(self, key, full=False):
        if not key[2]:
            return self._text(self._at(key, "at", "datetime")[1])
        stamp = key[2].astimezone(_zone(self._config["time_zone"]))
        return stamp.strftime("%Y-%m-%d %H:%M:%S %Z" if full else "%H:%M")

    def _position(self, key):
        pt, status = self._at(key, "pos", "point")
        if status != "valid":
            return (self._text("dsc_absent" if status == "missing" else status),)
        if getattr(self._entry(key).get("pos"), "reference", "") not in ("", "WGS84"):
            return (self._text("ref_mismatch"),)
        return coordinates(self, pt, "dd" if self._expanded else "dm")

    def _identifier(self, key):
        return key[0] or self._text(self._at(key, "mmsi", "str")[1] if key[0] is None else "missing")

    def _summary(self):
        key = self.selected_id()
        if key is None:
            return self._text("empty" if self.quality("calls") == "valid" else self.quality("calls"))
        return "  ·  ".join((key[1] or self._text("unknown"), self._identifier(key),
                            self._time(key, True), *self._position(key), self._text("dsc_readonly")))

    def _wide(self):
        return self.width() >= 524

    def _boxes(self):
        rows = super()._boxes()
        if self._wide():
            for box in rows.values():
                box.setWidth(self.width()*.49-T("layout.inline.gap"))
        return rows

    def _draw(self, p, area):
        boxes = self._boxes()
        if not boxes:
            label(p, area, self._summary(), "text.secondary")
            return
        w = next(iter(boxes.values())).width()
        head = QRectF(T("layout.inline.gap"), 0, w, self._head_height)
        label(p, head.adjusted(12, 0, -82, 0), self._text("dsc_kind")+"   ·   "+self._config["time_zone"],
              "text.secondary", "sm", align=Qt.AlignLeft, weight="medium")
        index = self._ordered().index(self._selected)+1
        label(p, head.adjusted(0, 0, -6, 0), f"‹  {index} / {len(self._index)}  ›", "text.secondary",
              "sm", align=Qt.AlignRight)
        for key, box in boxes.items():
            selected = key == self._selected
            role = "instrument.actual" if selected else "text.primary"
            if selected:
                p.setPen(Qt.NoPen)
                p.setBrush(ink("primary.subtle"))
                p.drawRoundedRect(box, T("radius.md"), T("radius.md"))
            center = QPointF(box.left()+15, box.center().y())
            p.setPen(pen("border.strong"))
            p.drawLine(QPointF(center.x(), box.top()), QPointF(center.x(), box.bottom()))
            p.setPen(pen(role, 2))
            p.setBrush(ink(role if selected else "bg.base"))
            p.drawEllipse(disc(center, 5))
            row = box.adjusted(32, 0, -10, 0)
            if not self._wide():
                row.setHeight(box.height()/2)
                label(p, row.translated(0, row.height()), self._identifier(key), role, align=Qt.AlignLeft)
            label(p, row.adjusted(0, 0, -64, 0), key[1] or self._text("unknown"), role, "md",
                  align=Qt.AlignLeft, weight="semibold")
            label(p, row, self._time(key), role, "sm", align=Qt.AlignRight)
        key = self._selected
        foot = QRectF(8, self.height()-46, self.width()-16, 40)
        if self._wide():
            panel = QRectF(self.width()*.52, 6, self.width()*.48-12, self.height()-54)
            p.setPen(pen("border"))
            p.drawLine(panel.topLeft(), panel.bottomLeft())
            row = panel.adjusted(18, 0, -4, 0)
            row.setHeight(panel.height()/6)
            label(p, row, self._text("dsc_station"), "text.secondary", "sm", align=Qt.AlignLeft)
            label(p, row.translated(0, row.height()), self._identifier(key), "instrument.actual",
                  "display" if row.height() > 32 else "title.lg", align=Qt.AlignLeft, weight="semibold")
            label(p, row.translated(0, 2*row.height()), self._time(key, True), "text.secondary", "sm",
                  align=Qt.AlignLeft)
            label(p, row.translated(0, 3*row.height()), self._text("dsc_position"), "text.secondary", "sm",
                  align=Qt.AlignLeft)
            for i, text in enumerate(self._position(key)):
                label(p, row.translated(0, (i+4)*row.height()), text, "text.primary", "title.md",
                      align=Qt.AlignLeft, weight="medium")
            label(p, foot, self._text("dsc_readonly"), "text.secondary", "sm", align=Qt.AlignRight)
        else:
            detail = "    ".join(self._position(key))
            label(p, foot, detail if self._expanded else self._time(key, True), "text.secondary", "sm")
