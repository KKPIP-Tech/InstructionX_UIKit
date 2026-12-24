# -*- coding: utf-8 -*-
"""原生飞行仪表。仅依据传入的显示快照作图。"""

from __future__ import annotations

from math import floor, hypot

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPolygonF

from .._instruments.base import DataInstrument
from .._instruments.compass import Compass
from .._instruments.drawing import arc, clipped, disc, ink, label, pen, polar
from .._instruments.readouts import readout, split
from ..theme import T


class Attitude(DataInstrument):
    """姿态仪。俯仰向上为正，右坡度为正。两轴均可信时才叠加姿态背景。"""

    _title = "A02"
    _fields = {"pitch": "deg", "roll": "deg"}
    _defaults = {"ladder_step": 5, "show_bank_scale": True}
    _limits = {"ladder_step": (1, 30)}

    def _direction(self, field):
        value = self._value(field)
        if value is None:
            return ""
        if value == 0:
            return self._text("level")
        if field == "pitch":
            return self._text("pitch_up" if value > 0 else "pitch_down")
        return self._text("bank_right" if value > 0 else "bank_left")

    def _describe(self, field):
        return " ".join(filter(None, (self._direction(field), super()._describe(field))))

    def _draw(self, p, area):
        pad = T("layout.inset.pad_x")
        rect = area.adjusted(pad, pad, -pad, -pad)
        face, cells, wide = split(rect, 2)
        if face.isEmpty():
            return
        pitch, roll = (self._value(k, trusted=True) for k in self._fields)
        mask = QPainterPath()
        mask.addRoundedRect(face, T("radius.lg"), T("radius.lg"))
        with clipped(p, mask):
            if pitch is None or roll is None:
                p.fillRect(face, ink("bg.muted"))
                state = self.quality("pitch" if pitch is None else "roll")
                label(p, face, self._text(state), "text.secondary", weight="medium")
            else:
                self._horizon(p, face, pitch, roll)
        for field, cell in zip(self._fields, cells):
            title = self._name(field)
            if wide and self._direction(field):
                title += " · " + self._direction(field)
            readout(self, p, cell, field, wide=wide, caption=title)

    def _horizon(self, p, face, pitch, roll):
        center = face.center()
        size = min(face.width(), face.height())
        unit = size / 44
        edge = hypot(face.width(), face.height())
        # 在固定机身坐标中先旋转，再沿俯仰梯的局部纵轴位移。
        p.save()
        p.translate(center)
        p.rotate(-float(roll % 360))
        y = min(edge, max(-edge, pitch * unit))
        p.fillRect(QRectF(-edge, -edge, 2 * edge, edge + y), ink("instrument.sky"))
        p.fillRect(QRectF(-edge, y, 2 * edge, edge - y), ink("instrument.ground"))
        p.setPen(pen("instrument.horizon", max(1.5, size * .009)))
        p.drawLine(QPointF(-edge, y), QPointF(edge, y))
        step = self._config["ladder_step"]
        p.setPen(pen("instrument.horizon", max(1, size * .006)))
        for index in range(-floor(90 / step), floor(90 / step) + 1):
            angle = index * step
            pos = (pitch - angle) * unit
            major = index % 2 == 0
            if not index or abs(pos) > size * .29 or (not major and size < 145):
                continue
            length = size * (.16 if major else .08)
            p.drawLine(QPointF(-length, pos), QPointF(length, pos))
            if major and size >= 180 and step * unit >= 9:
                for x in (-length - 32, length + 4):
                    label(p, QRectF(x, pos - 10, 28, 20), f"{abs(angle):g}",
                          "instrument.horizon", "sm", weight="semibold")
                p.setPen(pen("instrument.horizon", max(1, size * .006)))
        p.restore()
        if self._config["show_bank_scale"] and size > 130:
            radius = size * .39
            arc(p, center, radius, -60, 120, "instrument.horizon", 1.4)
            for deg in (-60, -45, -30, -20, -10, 0, 10, 20, 30, 45, 60):
                length = size * (.045 if deg % 30 == 0 else .024)
                p.drawLine(polar(center, radius, deg), polar(center, radius + length, deg))
            tip = -float(roll % 360)
            p.setPen(Qt.NoPen)
            p.setBrush(ink("instrument.airframe"))
            p.drawPolygon(QPolygonF([polar(center, radius, tip),
                                     polar(center, radius - .055 * size, tip - 4),
                                     polar(center, radius - .055 * size, tip + 4)]))
        p.save()
        p.translate(center)
        for role, weight in (("instrument.outline", .034), ("instrument.airframe", .016)):
            p.setPen(pen(role, max(1.5, weight * size)))
            for side in (-1, 1):
                x = side * size
                p.drawPolyline(QPolygonF([QPointF(x * .34, 0), QPointF(x * .14, 0),
                                         QPointF(x * .14, size * .044)]))
        p.setPen(pen("instrument.outline", max(1, size * .007)))
        p.setBrush(ink("instrument.airframe"))
        p.drawRect(disc(QPointF(), max(3, size * .022)))
        p.restore()


class Heading(Compass):
    """航向仪。机头固定，空心标记给出同基准的选定航向。"""

    _title = "A05"
    _fields = {"heading": "deg", "selected_heading": "deg?", "reference": "str"}
    _defaults = {"face": "rose", "tick_deg": 5, "pad_digits": 3}
    _choices = {"face": ("rose", "arc")}
    _limits = {"tick_deg": (1, 30), "pad_digits": (1, 4)}

    def _validate_config(self, candidate):
        step = candidate["tick_deg"]
        if type(step) is not int or 360 % step or type(candidate["pad_digits"]) is not int:
            raise ValueError("角度分度必须整除 360，位数使用整数")
