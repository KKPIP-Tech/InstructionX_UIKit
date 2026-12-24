# -*- coding: utf-8 -*-
"""剖面、态势图层与外部视口。宿主负责底图、采样、告警和设备数据。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from math import ceil, floor, hypot

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from .._instruments.base import DataInstrument
from .._instruments.channels import finite, member, sequence
from .._instruments.drawing import clipped, disc, ink, label, marker, pen, polar
from .._instruments.layers import DataLayer
from .._instruments.vectors import aircraft
from ..theme import T


class VerticalProfile(DataInstrument):
    """沿航空器航路或航迹显示同基准高程。每个断点独立中断对应曲线。"""

    station_selected = Signal(float, arguments=["distance_nm"])
    _title = "R09"
    _fields = {"distance": "nm[]", "terrain": "ft?[]", "path": "ft[]", "own_alt": "ft",
               "constraints": "record[]", "datum": "str", "basis": "str"}
    _defaults = {"range_nm": 40, "show_path": True}
    _limits = {"range_nm": (.01, 100000)}
    _preferred = (680, 324)
    _minimum = (310, 230)

    def __init__(self, parent=None, *, clock=None):
        self._distance = None
        self._basis = None
        self._dragging = False
        self._stations = {}
        self._limits_at = ()
        super().__init__(parent, clock=clock)

    def _configured(self, previous):
        self._changed(None)
        self._accessible()

    def _changed(self, previous):
        basis = (self._value("basis",trusted=True), self._value("datum",trusted=True))
        if basis != self._basis:
            self._dragging = False
            self._distance = None
        self._basis = basis
        self._stations.clear()
        self._limits_at = ()
        if not all(basis):
            self._distance = None
            return
        now = self._now()
        limit = self._config["range_nm"]

        def read(value, kind):
            if kind == "ft" and getattr(value,"reference","") not in ("",basis[1]):
                return None
            return member(value, kind, now, trusted=True)[0]

        def height(field, idx):
            items = sequence(self._value(field, trusted=True))
            if idx >= len(items) or self._channels.readings[field].reference not in ("", basis[1]):
                return None
            return read(items[idx], "ft")

        for i, item in enumerate(sequence(self._value("distance", trusted=True))):
            d = read(item,"nm")
            if d is None or d < 0 or d > limit:
                continue
            if self._stations and d <= next(reversed(self._stations)):
                continue
            self._stations[d] = (i, height("terrain", i), height("path", i))
        self._limits_at = tuple((d, alt) for row in sequence(self._value("constraints", trusted=True))
                                if isinstance(row, Mapping) and (d := read(row.get("at"),"nm")) is not None
                                and 0 <= d <= limit and (alt := read(row.get("alt"),"ft")) is not None)
        if self._distance not in self._stations:
            self._distance = next(iter(self._stations), None)

    def selected_distance(self) -> float | None:
        """当前游标的沿程距离，单位海里。基线无效时为空。"""
        return self._distance

    def _summary(self):
        if self._distance is None:
            return super()._summary()
        _, ground, path = self._stations[self._distance]
        def height(v):
            return f"{v:g} "+self._unit("own_alt") if v is not None else self._text("missing")
        return "  ·  ".join((f"{self._distance:g} "+self._text("unit.distance","NM"),
                            self._name("terrain")+" "+height(ground), self._name("path")+" "+height(path)))

    def _choose(self, d):
        if d != self._distance:
            self._distance = d
            self._accessible()
            self.update()
            self.station_selected.emit(d)

    def _plot(self):
        return QRectF(self.rect()).adjusted(62, 44, -28, -60)

    def _pick(self, x):
        if self._stations:
            box = self._plot()
            d = (x-box.x())/max(1.,box.width())*self._config["range_nm"]
            self._choose(min(self._stations, key=lambda station: abs(station-d)))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left,Qt.Key_Right) and self._stations and not self._details:
            keys = tuple(self._stations)
            i = keys.index(self._distance)+(1 if event.key()==Qt.Key_Right else -1)
            self._choose(keys[min(len(keys)-1,max(i,0))])
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button()==Qt.LeftButton and not self._details and self._plot().contains(event.position()):
            self._dragging = True
            self._pick(event.position().x())
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.LeftButton:
            self._pick(event.position().x())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button()==Qt.LeftButton:
            self._dragging = False
            self._pick(event.position().x())
            return
        super().mouseReleaseEvent(event)

    def _draw(self, p, area):
        box = self._plot()
        limit = self._config["range_nm"]
        header = self._format("basis")+"   /   "+self._format("datum")+"   ·   "+self._unit("own_alt")
        label(p, QRectF(10, 3, area.width()-20, 32),
              header+f"    ·    {limit:g} "+self._text("unit.distance","NM"),
              "instrument.actual", weight="semibold")
        if not self._stations or box.isEmpty():
            label(p, box, self._text("empty"), "text.secondary")
            return
        own = self._value("own_alt",trusted=True)
        if self._channels.readings["own_alt"].reference not in ("", self._basis[1]):
            own = None
        heights = [0.] + [h for _,a,b in self._stations.values() for h in (a,b) if h is not None]
        heights.extend(alt for d, alt in self._limits_at)
        if own is not None:
            heights.append(own)
        low = floor(min(heights)/500)*500
        high = max(low+1000, ceil(max(heights)/500)*500+500)

        def point(d, alt):
            return QPointF(box.left()+d/limit*box.width(), box.bottom()-(alt-low)/(high-low)*box.height())

        for i in range(5):
            d, alt = limit*i/4, low+(high-low)*i/4
            pos = point(d,alt)
            p.setPen(pen("instrument.grid", opacity=.4))
            p.drawLine(point(0,alt),point(limit,alt))
            p.drawLine(point(d,low),point(d,high))
            label(p,QRectF(2,pos.y()-10,50,20),f"{alt:g}","text.secondary","sm",align=Qt.AlignRight)
            label(p,QRectF(pos.x()-24,box.bottom()+2,48,22),f"{d:g}","text.secondary","sm")
        previous = None
        for d, (idx, ground, path) in self._stations.items():
            if previous and idx == previous[0]+1:
                _, x, g, h = previous
                if g is not None and ground is not None:
                    p.setBrush(ink("instrument.ground", .78))
                    p.setPen(Qt.NoPen)
                    p.drawPolygon(QPolygonF([point(x,low),point(x,g),point(d,ground),point(d,low)]))
                if self._config["show_path"] and h is not None and path is not None:
                    p.setPen(pen("instrument.selected", 2))
                    p.drawLine(point(x,h),point(d,path))
            previous = idx, d, ground, path
        for d, alt in self._limits_at:
            pos = point(d,alt)
            marker(p, pos+QPointF(0,5), 0, 0, 5, hollow=True)
            if box.width() > 380:
                label(p, QRectF(pos.x()-36,pos.y()-30,72,22), f"{alt:g}", "instrument.selected","sm")
        p.setPen(pen("instrument.actual",1.5,True))
        p.drawLine(point(self._distance,low),point(self._distance,high))
        if own is not None:
            aircraft(p,point(0,own),16,side=True)
        label(p,QRectF(6,area.bottom()-32,area.width()-12,28),self._summary(),"text.primary","sm")
