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
from .._instruments.model import EchoFrame, ViewState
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


class MarineRadar(Radar):
    """船用雷达。回波从艏线起顺时针采样，游标按真方位和海里保存。"""

    view_changed = Signal(str, float, arguments=["orientation", "range_nm"])
    _title = "R02"
    _fields = {
        "scan_id": "str", "range": "nm", "own": "point?", "heading": "deg?",
        "reference": "str", "intensity": "int[][]", "valid": "bool[][]",
    }
    _defaults = {"orientation": "north", "motion": "relative", "ring_step_nm": 2}
    _choices = {"orientation": ("north", "heading"), "motion": ("relative", "true")}
    _limits = {"ring_step_nm": (.001, 1e6)}

    def __init__(self, parent=None, *, clock=None):
        self._range_nm = None
        super().__init__(parent, clock=clock)

    def _heading(self):
        value = self._value("heading", trusted=True)
        ref = self._value("reference", trusted=True)
        channel_ref = self._channels.readings["heading"].reference
        if value is not None and ref == "T" and channel_ref in ("", ref):
            return value % 360
        return None

    def _changed(self, previous):
        super()._changed(previous)
        if self._channels.packet is None:
            self._cursor = None
            self._range_nm = None
        if self._heading() is None:
            self._cursor = None

    def _extent(self):
        return self._range_nm or super()._extent()

    def _origin(self):
        return self._heading() or 0 if self._config["orientation"] == "heading" else 0

    def _axis(self):
        extent = self._extent()
        if extent is None:
            return None
        body = self._areas()[1]
        radius = min(body.width() * .5 - 36, body.height() * .5 - 22)
        if radius <= 1:
            return None
        return PolarView(body.center(), radius, extent, -self._origin())

    def _echo_axis(self, axis):
        # 第一束位于艏线，未知真艏向时仅保留相对回波。
        full_range = super()._extent()
        if full_range is None:
            return None
        return PolarView(axis.center, axis.radius * full_range / axis.extent, full_range,
                         (self._heading() or 0) - self._origin())

    def _view_info(self):
        return self._config["orientation"], self._extent() or 0.

    def set_orientation(self, orientation: str) -> None:
        """设置 north 或 heading，不改变观测坐标或触发用户操作信号。"""
        self.set_config(orientation=orientation)

    def set_view_state(self, payload: ViewState | dict | None) -> None:
        """设置 orientation 和 range_nm。None 恢复北向上和原扫描量程。"""
        self._check_thread()
        if payload is None:
            payload = {"orientation": "north", "range_nm": None}
        if not isinstance(payload, (dict, ViewState)) or payload.keys() - {"orientation", "range_nm"}:
            raise TypeError("未知雷达视口字段")
        extent = payload.get("range_nm", self._range_nm)
        if extent is not None and (not finite(extent) or not .0001 <= extent <= 1e6):
            raise ValueError("视口海里数超出范围")
        self.set_orientation(payload.get("orientation", self._config["orientation"]))
        self._range_nm = extent
        self._invalidate()

    def view_state(self) -> ViewState:
        """当前实际朝向配置和视口量程。"""
        return ViewState(orientation=self._config["orientation"], range_nm=self._extent())

    def geographic_available(self) -> bool:
        """只有本船位置和真艏向同时有效时允许地理叠加。"""
        return self._value("own", trusted=True) is not None and self._heading() is not None

    def project(self, bearing: float, distance_nm: float) -> QPointF | None:
        """真方位、海里转为控件逻辑像素。无法配准时不生成虚假坐标。"""
        view = self._axis()
        if not finite(bearing) or not finite(distance_nm) or distance_nm < 0:
            raise ValueError("方位与距离无效")
        return view.project(bearing % 360, distance_nm) if view and self._heading() is not None else None

    def unproject(self, point: QPointF) -> tuple[float, float] | None:
        """将视口内像素反投影到真方位和海里。"""
        view = self._axis()
        if view is None or self._heading() is None:
            return None
        angle, distance = view.inverse(point)
        return (angle, distance) if distance <= view.extent + 1e-8 else None

    def _cursor_text(self):
        if self._cursor is None or self._heading() is None or self._axis() is None:
            return ""
        angle, distance = self._cursor
        return (f"{(angle-self._origin()) % 360:05.1f}{self._text('unit.deg', '°')}   "
                f"{distance:.2f} {self._unit('range')}")

    def _zoom(self, factor):
        extent, full = self._extent(), super()._extent()
        if extent and full:
            new = min(1e6, max(.0001, min(full * 4, max(full / 16, extent * factor))))
            self.set_view_state({"range_nm": new})

    def _action(self, action):
        old = self._view_info()
        if action in ("heading", "north"):
            self.set_orientation(action)
        elif action == "reset":
            self.set_view_state(None)
        else:
            self._zoom(action)
        if self._view_info() != old:
            self.view_changed.emit(*self._view_info())

    def keyPressEvent(self, event):
        action = {Qt.Key_N: "north", Qt.Key_H: "heading", Qt.Key_Plus: .8, Qt.Key_Equal: .8,
                  Qt.Key_Minus: 1.25, Qt.Key_Home: "reset"}.get(event.key())
        if not self._details and action is not None:
            self._action(action)
        elif self._heading() is None and not self._details and event.key() in (
            Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right
        ):
            event.ignore()
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event):
        if not self._details and event.angleDelta().y() and self._extent():
            self._action(.8 if event.angleDelta().y() > 0 else 1.25)
            event.accept()
        else:
            event.ignore()

    def mousePressEvent(self, event):
        if self._heading() is not None:
            super().mousePressEvent(event)

    def _draw(self, p, area):
        axis = self._axis()
        _, body, side, _ = self._areas()
        heading = self._heading()
        orientation = self._text(self._config["orientation"] + "_up")
        if heading is None and self._grid:
            orientation = self._text("azimuth_unknown")
        unit = self._unit("range")
        extent = f"{axis.extent:g} {unit}" if axis else self._text("blank")
        title = extent + "  ·  " + orientation
        if axis and self._grid is not None:
            self._static.draw(p, self, (axis, heading), lambda painter: self._scope(painter, axis))
            self._draw_cursor(p)
        else:
            label(p, body, self._status(), "text.secondary", "title.md")
        heading_text = self._format("heading")
        if heading is not None:
            heading_text = f"{round(heading)%360:03d}{self._unit('heading')} {self._value('reference')}"
        self._chrome(p, title, [
            (self._name("heading"), heading_text),
            (self._text("rings"), f"{self._config['ring_step_nm']:g} {unit}"),
            (self._text("motion"), self._text("relative" if self._config["motion"] == "relative" else "true_motion")),
            (self._name("own"), self._position_text()),
        ])

    def _position_text(self):
        own = self._value("own", trusted=True)
        return f"{own[0]:.3f}, {own[1]:.3f}" if own is not None else self._text("no_position")

    def _scope(self, p, axis):
        from PySide6.QtGui import QPainterPath
        c, r = axis.center, axis.radius
        path = QPainterPath()
        path.addEllipse(disc(c, r))
        with clipped(p, path):
            p.fillPath(path, ink("bg.muted"))
            echo = self._echo_axis(axis)
            if echo:
                self._paint_echo(p, echo, disc(c, r))
        p.setBrush(Qt.NoBrush)
        p.setPen(pen("instrument.grid", 1))
        for value in self._rings(axis.extent):
            p.drawEllipse(disc(c, r * value / axis.extent))
        ticks(p, c, r + 6, 0, 360, 72, 3, length=6, minor=r > 115)
        for angle in range(0, 360, 45 if r >= 96 else 90):
            pt = polar(c, r + 15, angle)
            label(p, QRectF(pt.x()-18, pt.y()-9, 36, 18), f"{angle:03d}",
                  "text.secondary", "xs", weight="medium")
        if self._heading() is not None:
            angle = self._heading() - self._origin()
            p.setPen(pen("text.primary", 1.5))
            p.drawLine(c, polar(c, r, angle))
            p.save()
            p.translate(c)
            p.rotate(angle)
            p.setBrush(ink("bg.base"))
            p.drawPolygon(QPolygonF([QPointF(0, -10), QPointF(4, -4), QPointF(4, 8),
                                    QPointF(-4, 8), QPointF(-4, -4)]))
            p.restore()
