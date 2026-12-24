# -*- coding: utf-8 -*-
"""航行仪表。输入由船载设备的外部适配器或其他宿主提供。"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from .._instruments.base import DataInstrument
from .._instruments.compass import Compass
from .._instruments.drawing import arc, delta, ink, label, marker, pen, polar, ticks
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
