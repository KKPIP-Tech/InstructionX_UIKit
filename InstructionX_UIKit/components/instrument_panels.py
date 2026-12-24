# -*- coding: utf-8 -*-
"""使用真实子表和同帧只读输入的仪表组合。"""

from __future__ import annotations

from math import floor

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QPainterPath

from .._instruments.model import FlightFrame, VesselFrame
from .._instruments.panels import Mosaic
from .._instruments.layers import LayerHost
from .._instruments.drawing import clipped, disc, ink, label, marker, pen
from ..theme import T
from .flight_instruments import Airspeed, Attitude, BaroAltitude, Heading, TurnCoordinator, VerticalSpeed
from .marine_instruments import Depth, MarineHeading, MarineSpeed, RateOfTurn, RudderAngle, SteeringMode


class SixPack(Mosaic):
    """三列两排经典六联表，放大前后使用同一组数据和实例。"""

    _title = "B01"
    _payload = FlightFrame
    _fields = {"airspeed": "A01", "attitude": "A02", "baro_altitude": "A03", "turn": "A04", "heading": "A05", "climb": "A06"}
    _defaults = {"show_labels": True, "zoomable": True}
    _instruments = {
        "airspeed": Airspeed, "attitude": Attitude, "baro_altitude": BaroAltitude,
        "turn": TurnCoordinator, "heading": Heading, "climb": VerticalSpeed,
    }


class ConningDisplay(Mosaic):
    """模式、航向、速度、水深与操舵状态。定位超时不会影响独立的传感器。"""

    _title = "B03"
    _payload = VesselFrame
    _fields = {"heading": "M01", "speed": "M02", "turn": "M03", "rudder": "M04", "depth": "M05", "steering": "M06"}
    _instruments = {
        "heading": MarineHeading, "speed": MarineSpeed, "turn": RateOfTurn,
        "rudder": RudderAngle, "depth": Depth, "steering": SteeringMode,
    }
    _defaults = {"orientation": "heading_up", "show_order": True}
    _choices = {"orientation": ("heading_up", "north_up")}

    def __init__(self, parent=None, *, clock=None):
        super().__init__(parent, clock=clock)
        self._parts["steering"].set_config(compact_bar=True)

    def _configured(self, previous):
        super()._configured(previous)
        heading = self._config["orientation"] == "heading_up"
        self._parts["heading"].set_config(card_up="heading" if heading else "north")
        self._parts["rudder"].set_config(show_order=self._config["show_order"])

    def _move_focus(self, key):
        if key in (Qt.Key_Left, Qt.Key_Right):
            self.set_focus_instrument("heading")
            self._parts["heading"]._select("heading" if key == Qt.Key_Left else "course_over_ground")
            self._accessible()
        else:
            keys = tuple(self._parts)
            offset = 1 if key == Qt.Key_Down else -1
            self.set_focus_instrument(keys[(keys.index(self._current) + offset) % len(keys)])

    def _rects(self):
        w, h = self.width(), self.height()
        head = 54 if w >= 640 else 84
        lower = min(196, h//3)
        middle = h-head-lower
        split = round(w * .53)
        yield "steering", QRect(0, 0, w, head)
        yield "heading", QRect(0, head, split, middle)
        yield "speed", QRect(split, head, w-split, round(middle*.56))
        yield "depth", QRect(split, head+round(middle*.56), w-split, middle-round(middle*.56))
        if w >= 720:
            yield "turn", QRect(0, head+middle, w//2, lower)
            yield "rudder", QRect(w//2, head+middle, w-w//2, lower)
        else:
            yield "turn", QRect(0, head+middle, w, lower//2)
            yield "rudder", QRect(0, head+middle+lower//2, w, lower-lower//2)


class PrimaryFlightDisplay(LayerHost, Mosaic):
    """与经典六联表共享 FlightFrame。中间为姿态，两侧独立滚动，下方显示航向带。"""

    _title = "B02"
    _payload = FlightFrame
    _fields = SixPack._fields
    _instruments = SixPack._instruments
    _defaults = {"show_slip": True, "heading_span": 100, "show_pressure": True}
    _limits = {"heading_span": (20, 360)}

    def __init__(self, parent=None, *, clock=None):
        self._inspecting = False
        super().__init__(parent, clock=clock)

    def _arrange(self):
        for child in self._parts.values():
            child.hide()
        gap = T("layout.inline.gap")
        rect = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        h = rect.height()
        tape = max(74, rect.width()*.155)
        rate = max(74, rect.width()*.105)
        base = rect.adjusted(0, 0, 0, -min(64, h*.17))
        face = base.adjusted(tape + gap, 0, -tape-rate-gap*2, 0)
        self._slots = {
            "airspeed": QRectF(base.x(), base.y(), tape, base.height()),
            "attitude": face,
            "turn": QRectF(face.x(), face.bottom()-34, face.width(), 34),
            "baro_altitude": QRectF(face.right()+gap, base.y(), tape, base.height()),
            "climb": QRectF(base.right()-rate, base.y(), rate, base.height()),
            "heading": QRectF(rect.x(), base.bottom()+gap, rect.width(), rect.bottom()-base.bottom()-gap),
        }
        self.update()

    def _sync(self, now, previous, published):
        super()._sync(now, previous, published)
        self._schedule(now)
        self.update()

    def _schedule(self, now):
        ends = [c._channels.deadline for c in self._parts.values() if c._channels.deadline is not None]
        if self._channels.deadline is not None:
            ends.append(self._channels.deadline)
        self._channels.deadline = min(ends, default=None)
        super()._schedule(now)

    def mousePressEvent(self, event):
        if self._compact():
            return super().mousePressEvent(event)
        if event.button() == Qt.LeftButton:
            for key, rect in reversed(self._slots.items()):
                if rect.contains(event.position()):
                    self.set_focus_instrument(key)
                    self._inspecting = True
                    self.update()
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if self._compact():
            return super().keyPressEvent(event)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
            self._inspecting = not self._inspecting and event.key() != Qt.Key_Escape
            self.update()
        else:
            super().keyPressEvent(event)

    def _tape(self, p, key, field, step, caption):
        part = self._parts[key]
        box = self._slots[key]
        value = part._value(field)
        label(p, QRectF(box.x(), box.y(), box.width(), 24),
              self._text(caption)+"  "+part._unit(field), "text.secondary", "sm", weight="medium")
        tape = box.adjusted(0, 28, 0, -34)
        if tape.isEmpty():
            return
        p.fillRect(tape, ink("bg.muted"))
        if value is None:
            label(p, tape, self._text(part.quality(field)), "text.secondary")
        else:
            tick = max(26, tape.height()/7)
            center = tape.center().y()
            with clipped(p, tape):
                for n in range(-5, 6):
                    v = (floor(value/step)+n) * step
                    if key == "airspeed" and v < 0:
                        continue
                    y = center + (value-v)/step*tick
                    p.setPen(pen("text.secondary"))
                    x = tape.right() if key == "airspeed" else tape.left()
                    p.drawLine(QPointF(x, y), QPointF(x+(-12 if key == "airspeed" else 12), y))
                    label(p, QRectF(tape.left()+10, y-12, tape.width()-20, 24), f"{v:g}",
                          "text.secondary", "md", weight="medium")
            self._window(p, QRectF(box.x(), center-18, box.width(), 36), f"{value:g}")
        if key == "baro_altitude" and self._config["show_pressure"]:
            text = part._format("pressure_mode")+" "+part._format("pressure_setting")
            label(p, QRectF(box.x()-6, box.bottom()-32, box.width()+12, 28), text, scale="sm")

    def _window(self, p, box, text):
        p.setBrush(ink("bg.elevated"))
        p.setPen(pen("text.primary", 1.5))
        p.drawRoundedRect(box, T("radius.sm"), T("radius.sm"))
        label(p, box, text, "text.primary", "title.md", weight="semibold")

    def _guidance_area(self):
        minimum = any(layer._title == "A21" and layer.is_visible() for layer in self.layers())
        return self._slots["attitude"].adjusted(0, 0, -60 if minimum else 0, 0)

    def _flight_face(self):
        rect = self._guidance_area().adjusted(0, 24, 0, -4)
        if any(v._title == "A18" and v.is_visible() for v in self.layers()):
            rect = rect.adjusted(0, 0, -42, -38)
        return disc(rect.center(), min(rect.width(), rect.height())/2)

    def _attitude(self, p):
        part = self._parts["attitude"]
        box = self._guidance_area()
        pitch, roll = [part._value(k, trusted=True) for k in ("pitch", "roll")]
        label(p, QRectF(box.x(), box.y(), box.width(), 23),
              self._text("pitch")+" "+part._format("pitch")+"     "+self._text("bank")+" "+part._format("roll"),
              "text.secondary", "sm", weight="medium")
        face = self._flight_face()
        if face.width() <= 8:
            return
        path = QPainterPath()
        path.addEllipse(face)
        with clipped(p, path):
            if pitch is None or roll is None:
                p.fillRect(face, ink("bg.muted"))
                label(p, face, self._text(part.quality("pitch" if pitch is None else "roll")))
            else:
                part._horizon(p, face, pitch, roll)
        if self._config["show_slip"]:
            turn = self._parts["turn"]
            slip = turn._fraction("slip", "slip_span")
            track = QRectF(face.center().x()-48, face.bottom()-38, 96, 22)
            p.setPen(pen("text.secondary"))
            p.setBrush(ink("bg.base"))
            p.drawRoundedRect(track, 9, 9)
            if slip is not None:
                p.setBrush(ink("instrument.actual"))
                p.drawEllipse(disc(track.center()+QPointF(slip*39, 0), 6))
            else:
                label(p, track, self._text(turn.quality("slip")), scale="sm")

    def _rate(self, p):
        part = self._parts["climb"]
        box = self._slots["climb"]
        label(p, QRectF(box.x(), box.y(), box.width(), 24), self._text("vs"), "text.secondary", "sm")
        half = box.height()/2-48
        center = QPointF(box.x()+18, box.center().y()-14)
        span = part.config()["span"]
        if half < 12:
            return
        p.setPen(pen("instrument.grid", 1.5))
        p.drawLine(center-QPointF(0, half), center+QPointF(0, half))
        for i in range(-4, 5):
            y = center.y()-half*i/4
            p.setPen(pen("text.secondary"))
            p.drawLine(QPointF(center.x(), y), QPointF(center.x()+10, y))
            if i % 2 == 0:
                label(p, QRectF(center.x()+10, y-10, box.width()-28, 20), f"{i*span/4:g}",
                      "text.secondary", "xs")
        value = part._value("vertical_speed")
        if value is not None:
            y = center.y()-half * max(-1, min(1, value/span))
            marker(p, QPointF(center.x(), y), 270, 1, 6)
        text = part._number(value) if value is not None else self._text(part.quality("vertical_speed"))
        label(p, QRectF(box.x(), box.bottom()-52, box.width(), 24), text,
              "instrument.actual", "title.sm", weight="medium")
        label(p, QRectF(box.x(), box.bottom()-28, box.width(), 22), part._unit("vertical_speed"),
              "text.secondary", "sm")

    def _heading(self, p):
        box = self._slots["heading"]
        p.fillRect(box, ink("bg.muted"))
        part = self._parts["heading"]
        value = part._value("heading")
        if value is None:
            label(p, box, self._text(part.quality("heading")))
            return
        span = self._config["heading_span"]
        step = 10 if span <= 120 else 30
        with clipped(p, box):
            for i in range(-8, 9):
                angle = (floor(value/step) + i)*step
                x = box.center().x()+(angle-value)*box.width()/span
                p.setPen(pen("text.secondary"))
                p.drawLine(QPointF(x, box.y()), QPointF(x, box.y()+8))
                label(p, QRectF(x-24, box.center().y()-5, 48, 18), f"{angle%360:03d}",
                      "text.secondary", "sm")
        self._window(p, QRectF(box.center().x()-55, box.center().y()-18, 110, 36), part._format("heading"))

    def _draw(self, p, area):
        if self._compact():
            rows = sum(v.is_visible() and (v._title in ("A18", "A21") or
                       v._title == "R07" and v.is_active()) for v in self.layers())
            self._draw_compact(p, area.adjusted(0, 0, 0, -32*min(3, rows)))
            return
        self._tape(p, "airspeed", "ias", 10, "ias")
        self._tape(p, "baro_altitude", "altitude", self._parts["baro_altitude"].config()["tick_ft"], "alt")
        self._attitude(p)
        self._rate(p)
        self._heading(p)
        if self.hasFocus():
            p.setPen(pen("focus", 1.4, True))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self._slots[self._current])
        if self._inspecting:
            rect = QRectF(8, area.height()-66, area.width()-16, 58)
            p.fillRect(rect, ink("bg.elevated"))
            label(p, rect, self._summary(), "text.primary", "md", weight="medium")
