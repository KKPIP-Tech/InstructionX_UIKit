# -*- coding: utf-8 -*-
"""方向环和读数区。箭头朝向由标量的来向或去向语义决定。"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ..theme import T
from .base import DataInstrument
from .drawing import disc, ink, label, marker, pen, polar, ticks
from .readouts import split


def vessel(p, center, radius, bearing=0, role="text.primary"):
    p.save()
    p.translate(center)
    p.rotate(float(bearing % 360))
    p.setBrush(ink("bg.base"))
    p.setPen(pen(role, 2))
    p.drawPolygon(QPolygonF([QPointF(x*radius, y*radius) for x, y in
                             ((0, -1), (.32, -.48), (.32, .94), (-.32, .94), (-.32, -.48))]))
    p.drawLine(QPointF(0, -.48*radius), QPointF(0, radius*.28))
    p.restore()


def vector(p, center, start, end, angle, scale, role="instrument.actual"):
    a, b = polar(center, start, angle), polar(center, end, angle)
    p.setPen(pen(role, max(2., scale*.032)))
    p.drawLine(a, b)
    marker(p, b, angle+180 if end > start else angle, 0, max(3., scale*.048), role=role)


def compass_ring(view, p, center, radius, *, relative=False, origin=0.):
    p.setBrush(ink("bg.muted"))
    p.setPen(pen("border.strong"))
    p.drawEllipse(disc(center, radius))
    ticks(p, center, radius-1, -origin, 360, 72, 6, length=min(9, radius*.1), minor=radius > 62)
    for a in range(0, 360, 30 if radius > 106 else 90):
        text = str(a) if a%90 or relative else view._text(("north", "east", "south", "west")[a//90])
        label(p, disc(polar(center, radius*.77, a-origin), 17), text, "text.secondary", "sm",
              weight="semibold")


class DirectionView(DataInstrument):
    """北向盘或相对盘。方向失效后仍可查看独立速度。"""

    _preferred = (480, 292)
    _minimum = (240, 220)
    _incoming = False

    def _validate_config(self, candidate):
        if type(candidate["digits"]) is not int:
            raise ValueError("小数位需要整数")

    def _face(self):
        gap = T("layout.inline.gap")
        return split(QRectF(self.rect()).adjusted(gap, gap, -gap, -gap), 3)

    def _draw(self, p, area):
        face, cells, wide = self._face()
        center = face.center()
        radius = min(face.width(), face.height())/2-3
        angle, reference, rows = self._vector_info()
        if radius > 12:
            compass_ring(self, p, center, radius, relative=reference not in ("T", "M"))
            if self._incoming:
                vessel(p, center, radius*.16)
            if angle is not None and reference:
                if self._incoming:
                    vector(p, center, radius*.88, radius*.23, angle, radius)
                else:
                    if self._config["show_streamlines"]:
                        p.setPen(pen("instrument.grid", 1.5))
                        for side in (-1, 1):
                            start = polar(center, side*radius*.13, angle+90)
                            p.drawLine(polar(start, -radius*.43, angle), polar(start, radius*.44, angle))
                    vector(p, center, 0, radius*.65, angle, radius)
                    p.setPen(pen("instrument.actual", 2))
                    p.setBrush(ink("bg.base"))
                    p.drawEllipse(disc(center, max(3., radius*.045)))
        for box, (title, text) in zip(cells, rows):
            if self._incoming and box == cells[0]:
                p.fillRect(box.adjusted(0, 1, 0, -1), ink("primary.subtle"))
            align = Qt.AlignLeft if wide else Qt.AlignCenter
            h = min(64., box.height())
            line = QRectF(box.x()+4, box.center().y()-h/2, box.width()-8, h*.4)
            label(p, line, title, "text.secondary", "sm", align=align)
            label(p, QRectF(line.x(), line.bottom(), line.width(), h*.6), text,
                  "instrument.actual" if box == cells[1 if self._incoming else 0] else "text.primary",
                  "title.lg" if wide else "sm", align=align, weight="semibold")


def aircraft(p, center, radius, bearing=0, *, side=False, role="text.primary"):
    """侧视图的机腹对准基准点，俯视图绕机身中心顺时针旋转。"""
    outline = ((-1, -.54), (-.84, -.54), (-.57, -.34), (.61, -.34), (.9, -.29),
               (1, -.2), (.86, -.14), (.14, -.11), (-.18, .06), (-.39, .06),
               (-.21, -.12), (-.79, -.17)) if side else (
        (0, -1), (.09, -.79), (.1, -.18), (.92, .23), (.92, .36), (.1, .2),
        (.06, .74), (.33, .92), (.33, 1), (0, .94), (-.33, 1), (-.33, .92),
        (-.06, .74), (-.1, .2), (-.92, .36), (-.92, .23), (-.1, -.18), (-.09, -.79))
    p.save()
    p.translate(center)
    p.rotate(float(bearing % 360))
    p.setBrush(ink(role))
    p.setPen(Qt.NoPen)
    p.drawPolygon(QPolygonF([QPointF(x*radius, y*radius) for x, y in outline]))
    p.restore()
