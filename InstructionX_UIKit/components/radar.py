# -*- coding: utf-8 -*-
"""气象与航行雷达显示。只读已发布扫描数据，不控制发射或跟踪。"""

from __future__ import annotations

from math import cos, radians, sin
from numbers import Real

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from .._instruments.channels import Channels, finite
from .._instruments.drawing import arc, clipped, disc, ink, label, marker, pen, polar, ticks
from .._instruments.echo import PolarView
from .._instruments.model import EchoFrame
from .._instruments.radar import Radar
from ..theme import T


class WeatherRadar(Radar):
    """机载气象雷达。水平扇扫按方位、垂直剖面按仰角解释扇区两端。"""

    cursor_moved = Signal(float, float, arguments=["bearing", "distance_nm"])
    _title = "R01"
    _fields = {
        "scan_id": "str", "range": "nm", "sector": "deg[]", "intensity": "int[][]",
        "valid": "bool[][]", "reason": "str[][]?", "tilt": "deg", "gain": "str", "mode": "str",
    }
    _defaults = {"projection": "horizontal", "ring_step_nm": 20}
    _limits = {"ring_step_nm": (.001, 1e6)}
    _choices = {"projection": ("horizontal", "vertical")}

    def __init__(self, parent=None, *, clock=None):
        super().__init__(parent, clock=clock)
        self._slices = {"horizontal": self._channels, "vertical": Channels(self._fields, EchoFrame)}

    def _configured(self, previous):
        key = self._config["projection"]
        if previous["projection"] != key:
            self._cursor = None
            self._channels = self._slices[key]
            self._sync(self._now(), None, True)
            self._accessible()

    def reset_stream(self) -> None:
        """同时清除两种切片及游标，避免重放时带入上一次的扫描。"""
        self._check_thread()
        self._cursor = None
        for channels in self._slices.values():
            if channels is not self._channels:
                channels.gate.clear()
                channels.publish(None, self._now())
                channels.refresh(self._now())
        super().reset_stream()

    def set_slice(self, projection: str, payload: EchoFrame | dict | None) -> None:
        """向指定投影发布一帧，未选中的切片各保留一个快照。"""
        self._check_thread()
        if projection not in self._slices:
            raise ValueError(projection)
        if projection == self._config["projection"]:
            self.set_echo_frame(payload)
        else:
            self._slices[projection].publish(payload, self._now())

    def _changed(self, previous):
        super()._changed(previous)
        mode = self._value("mode", trusted=True)
        sector = self._value("sector", trusted=True)
        if self._channels.packet is None:
            self._cursor = None
        if mode and mode.upper() in ("STBY", "STANDBY"):
            self._scan_state = "standby"
            self._grid = None
            self._cursor = None
        elif mode is None or sector is None:
            self._scan_state = self.quality("mode" if mode is None else "sector")
            self._grid = None
        elif (len(sector) != 2 or not all(isinstance(v, Real) and not isinstance(v, bool)
                                           and -90 <= v <= 90 for v in sector)
              or sector[0] >= sector[1]):
            self._scan_state = "invalid"
            self._grid = None
        elif self._cursor:
            a, d = self._cursor
            if not sector[0] <= a <= sector[1] or d > (self._extent() or 0):
                self._cursor = None

    def _axis(self):
        extent = self._extent()
        sector = self._value("sector", trusted=True)
        if self._grid is None or sector is None or not extent:
            return None
        box = self._areas()[1].adjusted(28, 20, -28, -16)
        if box.isEmpty():
            return None
        start, stop = map(float, sector)
        vertical = self._config["projection"] == "vertical"
        angle = max(abs(start), abs(stop))
        sine = max(.01, sin(radians(angle)))
        if vertical:
            center = QPointF(box.left(), box.center().y())
            radius = min(box.width(), box.height() / (2*sine))
        else:
            radius = min(box.height(), box.width() / (2*sine))
            center = QPointF(box.center().x(), box.center().y() + radius * .5)
        return PolarView(center, radius, extent, 90 if vertical else 0, False, start, stop, vertical)

    def gate_at(self, angle: float, distance_nm: float) -> int | None:
        """返回显示等级 0 至 4。缺测为 −1，遮蔽为 −2，超出覆盖或待机时为 None。"""
        view = self._axis()
        return None if view is None else self._grid.at(view, angle, distance_nm)

    def _moved(self):
        self.cursor_moved.emit(*self._cursor)

    def _cursor_text(self):
        if self._grid is None:
            return ""
        return super()._cursor_text()

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_H, Qt.Key_V):
            self.set_config(projection="horizontal" if event.key() == Qt.Key_H else "vertical")
        else:
            super().keyPressEvent(event)

    def _draw(self, p, area):
        axis = self._axis()
        _, box, side, _ = self._areas()
        vertical = self._config["projection"] == "vertical"
        title = "  ·  ".join((self._format("mode"), self._text(self._config["projection"]),
                               self._format("range")))
        items = [(self._name(k), self._format(k)) for k in ("tilt", "gain")]
        if axis:
            unit = self._text("unit.deg", "°")
            items.append((self._text("elevation" if vertical else "bearing"),
                          f"{axis.start:g}{unit} … {axis.stop:g}{unit}"))
            if self._cursor:
                gate = self.gate_at(*self._cursor)
                value = self._text({-1: "uncovered", -2: "blocked", 0: "no_echo"}[gate]) if (
                    gate in (-1, -2, 0)) else str(gate)
                items.append((self._text("strength"), value))
            else:
                items.append((self._text("rings"), f"{self._config['ring_step_nm']:g} {self._unit('range')}"))
            with clipped(p, box):
                self._static.draw(p, self, (axis, self._config["ring_step_nm"]),
                                  lambda painter: self._sweep(painter, axis, box))
                self._draw_cursor(p)
        else:
            p.fillRect(box, ink("bg.muted"))
            label(p, box, self._status(), "text.secondary", "title.md")
        self._chrome(p, title, items)

    def _sweep(self, p, view, box):
        self._paint_echo(p, view, box)
        first = view.angle - view.stop if view.vertical else view.start
        last = view.angle - view.start if view.vertical else view.stop
        for distance in self._rings(view.extent):
            r = view.radius * distance / view.extent
            arc(p, view.center, r, first, last-first, "instrument.grid")
            xy = polar(view.center, r, last)
            offset = polar(xy, 12, last+90)
            label(p, QRectF(offset.x()-17, offset.y()-9, 34, 18), f"{distance:g}",
                  "text.secondary", "xs")
        count = 4 if view.radius >= 170 else 2
        for i in range(count+1):
            a = view.start + (view.stop-view.start)*i/count
            p.setPen(pen("instrument.grid", .9))
            p.drawLine(view.center, view.project(a, view.extent))
            xy = view.project(a, view.extent*(1+12/view.radius))
            label(p, QRectF(xy.x()-26, xy.y()-9, 52, 18),
                  f"{a:g}{self._text('unit.deg', '°')}", "text.secondary", "xs")
        marker(p, view.center, 270 if view.vertical else 180, 0, 5, role="text.primary")
