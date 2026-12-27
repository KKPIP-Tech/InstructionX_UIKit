# -*- coding: utf-8 -*-
"""气象与航行雷达显示。只读已发布扫描数据，不控制发射或跟踪。"""

from __future__ import annotations

from math import atan2, cos, degrees, hypot, radians, sin
from numbers import Real

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF, QRegion

from .._instruments.channels import Channels, finite, matches, sequence
from .._instruments.drawing import arc, clipped, disc, ink, label, marker, pen, polar, ticks
from .._instruments.echo import PolarView
from .._instruments.model import EchoFrame, TargetBatch, ViewState, DataMap
from .._instruments.base import Instrument, DataInstrument
from .._instruments.readouts import readout
from .._instruments.layers import DataLayer, Layer, LayerHost
from .._instruments.targets import TargetStore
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

    def activate_session(self, source: str, session: str, channel: str = "") -> None:
        """两种切片分别排序，共同切换指定来源和通道的活动会话。"""
        self._check_thread()
        for channels in self._slices.values():
            channels.gate.activate(source, channel, session)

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

    def _marks_key(self):
        view = self._axis()
        if view is None:
            return None
        # 同一扇面只变强度时保留刻度，但游标所在距离门的值仍需单独核对。
        gate = self._grid.at(view, *self._cursor) if self._cursor else None
        return (view, self._status(), self._cursor, gate, self._config["ring_step_nm"],
                *(self._format(key) for key in ("gain", "tilt", "mode", "range", "scan_id")))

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
                if self._viewport is None:
                    self._static.draw(p, self, (axis, self._config["ring_step_nm"]),
                                      lambda painter: self._sweep(painter, axis, box))
                else:
                    self._sweep(p, axis, box)
                self._draw_cursor(p)
        else:
            p.fillRect(box, ink("bg.muted"))
            label(p, box, self._status(), "text.secondary", "title.md")
        self._chrome(p, title, items)

    def _sweep(self, p, view, box):
        if self._viewport is None:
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


class MarineRadar(LayerHost, Radar):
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
        self._navigation = {}
        super().__init__(parent, clock=clock)

    def _heading(self):
        if "heading" in self._navigation:
            return self._navigation["heading"]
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

    def _marks_key(self):
        axis = self._axis()
        if self._grid is None or axis is None:
            return None
        # 不随艏向改变的量程圈、刻度、游标和底栏必须完全相同，才可局部重画。
        return ((axis, self._status(), self._cursor, self._position_text(), self._value("reference")),
                self._heading(), self._format("scan_id"), self._format("heading"))

    def _marks_damage(self, before, after):
        fixed, old, old_id, _ = before
        if fixed != after[0] or old is None or after[1] is None:
            return None
        axis, heading = fixed[0], after[1]
        head, _, side, _ = self._areas()
        region = QRegion()
        if old_id != after[2]:
            region |= QRegion(head.adjusted(head.width()*.65-2, -2, 2, 2).toAlignedRect())
        if old != heading:
            if not side.isEmpty():
                step = min(68., side.height()/4)
                region |= QRegion(QRectF(side.x()-2, side.y()-2, side.width()+4, step+4).toAlignedRect())
            for direction in (old, heading):
                c = axis.center
                tip = polar(c, axis.radius, direction + axis.angle)
                # 分段限定斜线的外接矩形，保留端帽、抗锯齿和中央船形所需的边距。
                region |= QRegion(disc(c, 16).toAlignedRect())
                steps = max(1, min(12, int(min(abs(tip.x()-c.x()), abs(tip.y()-c.y())) / 48)))
                for i in range(steps):
                    a = c + (tip-c) * (i/steps)
                    b = c + (tip-c) * ((i+1)/steps)
                    region |= QRegion(QRectF(a, b).normalized().adjusted(-4,-4,4,4).toAlignedRect())
        # 外部注入的艏向覆盖观测读数时，原始读数仍可能变化。
        return region if not region.isEmpty() else None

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
        """设置朝向、量程及可选的独立位置和真艏向。None 恢复扫描自身信息。"""
        self._check_thread()
        if payload is None:
            payload = {"orientation": "north", "range_nm": None, "own": None, "heading": None}
        if not isinstance(payload, (dict, ViewState)) or payload.keys() - {
            "orientation", "range_nm", "own", "heading"
        }:
            raise TypeError("未知雷达视口字段")
        nav = self._navigation.copy()
        for key in ("own", "heading"):
            if key in payload:
                v = payload[key]
                if v is None:
                    nav.pop(key, None)
                elif key == "heading" and finite(v):
                    nav[key] = v % 360
                elif key == "own" and isinstance(v, (list, tuple)) and matches("point", tuple(v)):
                    nav[key] = tuple(v)
                else:
                    raise ValueError(key)
        extent = payload.get("range_nm", self._range_nm)
        if extent is not None and (not finite(extent) or not .0001 <= extent <= 1e6):
            raise ValueError("视口海里数超出范围")
        self.set_orientation(payload.get("orientation", self._config["orientation"]))
        self._range_nm = extent
        self._navigation = nav
        self._invalidate()

    def view_state(self) -> ViewState:
        """当前实际朝向配置和视口量程。"""
        return ViewState(self._navigation, orientation=self._config["orientation"], range_nm=self._extent())

    def _own(self):
        return self._navigation.get("own", self._value("own", trusted=True))

    def geographic_available(self) -> bool:
        """只有本船位置和真艏向同时有效时允许地理叠加。"""
        return self._own() is not None and self._heading() is not None

    def project_position(self, position) -> QPointF | None:
        """在本船附近使用局部等距近似投影纬经度，仅供显示和拾取。"""
        if (not self.geographic_available() or not isinstance(position, (list, tuple))
                or not matches("point", tuple(position))):
            return None
        axis = self._axis()
        return self._project_position(position, axis) if axis is not None else None

    def _project_position(self, position, axis):
        """对已校验的经纬度复用同一帧的量程和方向。"""
        lat, lon = self._own()
        north = 60 * (position[0] - lat)
        east = 60 * ((position[1]-lon+180) % 360 - 180) * cos(radians(lat))
        return axis.project(degrees(atan2(east, north)) % 360, hypot(east, north))

    def position_at(self, point: QPointF):
        """反算视口拾取位置。缺少本船定位、极区或点在视口外时返回 None。"""
        value = self.unproject(point)
        if not self.geographic_available() or value is None:
            return None
        angle, distance = value
        lat, lon = self._own()
        if abs(cos(radians(lat))) < 1e-8:
            return None
        new_lat = lat + distance*cos(radians(angle))/60
        new_lon = lon + distance*sin(radians(angle))/(60*cos(radians(lat)))
        if abs(new_lat) <= 90:
            return new_lat, (new_lon+180) % 360-180
        return None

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
            if self._viewport is None:
                self._static.draw(p, self, (axis, heading), lambda painter: self._scope(painter, axis))
            else:
                self._scope(p, axis)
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
        own = self._own()
        return f"{own[0]:.3f}, {own[1]:.3f}" if own is not None else self._text("no_position")

    def _graduations(self, p, axis):
        c, r = axis.center, axis.radius
        p.setBrush(Qt.NoBrush)
        p.setPen(pen("instrument.grid", 1))
        for value in self._rings(axis.extent):
            p.drawEllipse(disc(c, r * value / axis.extent))
        ticks(p, c, r + 6, 0, 360, 72, 3, length=6, minor=r > 115)
        for angle in range(0, 360, 45 if r >= 96 else 90):
            pt = polar(c, r + 15, angle)
            label(p, QRectF(pt.x()-18, pt.y()-9, 36, 18), f"{angle:03d}",
                  "text.secondary", "xs", weight="medium")

    def _scope(self, p, axis):
        from PySide6.QtGui import QPainterPath
        c, r = axis.center, axis.radius
        if self._viewport is None:
            path = QPainterPath()
            path.addEllipse(disc(c, r))
            with clipped(p, path):
                p.fillPath(path, ink("bg.muted"))
                echo = self._echo_axis(axis)
                if echo:
                    self._paint_echo(p, echo, disc(c, r))
            self._graduations(p, axis)
        elif getattr(p, "_instrument_canvas", False):
            self._graduations(p, axis)
        else:
            key = (c, r, axis.extent, self._config["ring_step_nm"])
            self._static.draw(p, self, key, lambda painter: self._graduations(painter, axis))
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


class AirTrafficDisplay(Instrument):
    """多来源空中交通报告。缺失方位的目标仅保留列表记录。"""

    traffic_selected = Signal(str, str, arguments=["source", "track_id"])
    _title = "R06"
    _fields = {"source": "str", "traffic": "record[]"}
    _defaults = {"range_nm": 6, "alt_filter": "all", "orientation": "heading", "heading_deg": 0}
    _limits = {"range_nm": (.01, 1e5), "heading_deg": (0, 360)}
    _choices = {"alt_filter": ("all", "above", "below"), "orientation": ("heading", "north")}
    _preferred = (640, 400)
    _minimum = (320, 240)

    def __init__(self, parent=None, *, clock=None):
        self._store = TargetStore("traffic")
        self._rows = {}
        self._expanded = False
        self._list_only = False
        self._hits = []
        super().__init__(parent, clock=clock)

    def set_targets(self, payload: TargetBatch | dict | None) -> None:
        """按 source 完整替换。空 traffic 仅清除该来源的目标，None 清空所有来源。"""
        self._check_thread()
        if self._store.publish(payload, self._now()):
            self.refresh_data()

    def targets(self):
        """返回来源到 TargetBatch 的只读映射。"""
        return self._store.snapshot()

    def activate_session(self, source: str, session: str, channel: str = "") -> None:
        """按来源启用新的交通报告会话。"""
        self._check_thread()
        self._store.gate.activate(source, channel, session)

    def reset_stream(self) -> None:
        """重置全部来源的排序和选择。"""
        self._check_thread()
        self._store.gate.clear()
        self.set_targets(None)

    def refresh_data(self):
        """独立撤下过期来源，保留其他来源与仍有效的选择。"""
        self._check_thread()
        now = self._now()
        self._rows = self._store.rows(now)
        states = {self._store.state(batch, now) for batch in self._store.batches.values()}
        state = next((s for s in ("valid", "suspect", "stale", "invalid") if s in states), "missing")
        old = self._channels.states["traffic"]
        self._channels.states = {"traffic": state, "source": state}
        self._channels.deadline = self._store.deadline(now)
        self._schedule(now)
        self._accessible()
        self.update()
        if old != state:
            self.quality_changed.emit("traffic", old, state)

    def selected_target(self):
        """返回当前选中目标的来源和编号，未选中时返回 None。"""
        return self._store.selected

    def _summary(self):
        current = self._store.selected
        if current in self._rows:
            return " · ".join((current[0], current[1], self._report(self._rows[current])))
        return f"{self._text('traffic')} {len(self._rows)} · {self._text(self.quality('traffic'))}"

    def _visible(self):
        mode = self._config["alt_filter"]
        for key, row in self._rows.items():
            altitude = row.get("relative_alt")
            if (mode == "all" or row.get("state") in ("TA", "RA", "alert", "warning")
                    or not finite(altitude) or (altitude >= 0 if mode == "above" else altitude <= 0)):
                yield key

    def _configured(self, previous):
        if self._store.selected not in tuple(self._visible()):
            self._store.selected = None
        self._accessible()

    def _geometry(self):
        pad = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(pad, pad+24, -pad, -pad)
        if self.width() < 460 and self._list_only:
            return QRectF(), area
        width = min(238., area.width() * .39)
        if self.width() < 460:
            return area.adjusted(0, 0, 0, -44), QRectF(area.x(), area.bottom()-44, area.width(), 44)
        return (area.adjusted(0, 0, -width-pad, 0),
                QRectF(area.right()-width, area.top(), width, area.height()))

    def target_position(self, source: str, track_id: str) -> QPointF | None:
        """取得实际可绘制的目标位置，缺方位、超量程或筛选隐藏时返回 None。"""
        key = (source, track_id)
        if key not in self._rows or key not in self._visible():
            return None
        return self._point(self._rows[key], self._geometry()[0])

    def _point(self, row, face):
        distance, angle = row.get("range"), row.get("bearing")
        maximum = self._config["range_nm"]
        radius = min(face.width(), face.height())/2-24
        if radius < 8 or not finite(angle) or not finite(distance) or not 0 <= distance <= maximum:
            return None
        if self._config["orientation"] == "north":
            angle += self._config["heading_deg"]
        return polar(face.center(), radius * distance/maximum, angle % 360)

    def _altitude(self, row):
        alt = row.get("relative_alt")
        number = f"{round(alt / 100):+03d}" if finite(alt) else self._text("blank")
        trend = {"up": "↑", "down": "↓", "climb": "↑", "descend": "↓"}.get(str(row.get("trend")), "")
        return number + trend

    def _report(self, row):
        position = "" if finite(row.get("bearing")) else self._text("no_bearing")
        return "  ".join(filter(None, (self._altitude(row), str(row.get("state", "")), position)))

    def _select(self, key):
        self._expanded = False
        if self._store.selected == key:
            return
        self._store.selected = key
        self._accessible()
        self.update()
        if key:
            self.traffic_selected.emit(*key)

    def keyPressEvent(self, event):
        key = event.key()
        keys = list(self._visible())
        current = self._store.selected
        if key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Right, Qt.Key_Left) and keys:
            sign = 1 if key in (Qt.Key_Down, Qt.Key_Right) else -1
            index = keys.index(current) if current in keys else (-1 if sign == 1 else 0)
            self._select(keys[(index+sign) % len(keys)])
        elif key in (Qt.Key_Return, Qt.Key_Enter) and keys:
            if not current:
                self._select(keys[0])
            self._expanded = True
        elif key == Qt.Key_Space:
            self._list_only = not self._list_only
        elif key == Qt.Key_Escape:
            self._list_only = False
            self._select(None)
        else:
            return super().keyPressEvent(event)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for box, key in reversed(self._hits):
                if box.contains(event.position()):
                    if key is None:
                        self._list_only = not self._list_only
                        self.update()
                    elif key in self._rows:
                        self._select(key)
                    return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        face, side = self._geometry()
        self._hits.clear()
        keys = list(self._visible())
        selected = self._store.selected
        text = f"{self._config['range_nm']:g} {self._text('unit.NM')}   ·   {self._text('rel_alt')}"
        if self._expanded and selected in self._rows:
            text = self._summary()
        label(p, QRectF(10, 4, area.width()-20, 24), text, "instrument.actual",
              align=Qt.AlignLeft, weight="medium")
        if not face.isEmpty():
            self._draw_scope(p, face, keys)
        if self.width() < 460 and not self._list_only:
            desc = self._summary() if selected else f"{self._text('tracks')}   {len(keys)}"
            p.fillRect(side, ink("primary.subtle"))
            label(p, side, desc, "primary")
            self._hits.append((side, None))
            return
        line = max(44, self._hit_size())
        if self.width() < 460:
            tab = QRectF(side.x(), side.y(), side.width(), line)
            label(p, tab, self._title_text(), "primary")
            self._hits.append((tab, None))
            side.adjust(0, line, 0, 0)
        if not keys:
            state = self.quality("traffic")
            label(p, side, self._text("no_tracks" if state == "valid" else state), "text.secondary")
            return
        rows = max(1, int(side.height() // line))
        start = max(0, keys.index(selected) - rows + 1) if selected in keys else 0
        for i, key in enumerate(keys[start:start+rows]):
            row = self._rows[key]
            cell = QRectF(side.x(), side.y()+line*i, side.width(), line)
            self._hits.append((cell, key))
            p.fillRect(cell, ink("primary.subtle" if key == selected else "bg.base"))
            label(p, cell.adjusted(8, 0, -4, -line/2), "  ·  ".join(key),
                  "text.primary", "sm", align=Qt.AlignLeft, weight="medium")
            label(p, cell.adjusted(8, line/2, -4, 0), self._report(row),
                  "text.secondary", "sm", align=Qt.AlignLeft)

    def _draw_scope(self, p, face, keys):
        c, r = face.center(), min(face.width(), face.height())/2-24
        if r <= 6:
            return
        p.setBrush(ink("instrument.scope"))
        p.setPen(pen("instrument.grid"))
        p.drawEllipse(disc(c, r))
        p.setBrush(Qt.NoBrush)
        for step in (1, 2):
            p.drawEllipse(disc(c, r*step/3))
        for a in range(0, 360, 90):
            pt = polar(c, r+12, a)
            label(p, QRectF(pt.x()-16, pt.y()-9, 32, 18), f"{a:03d}", "text.secondary", "xs")
        marker(p, c, 180, -6, 6, role="text.primary")
        for key in keys:
            row = self._rows[key]
            pt = self._point(row, face)
            if pt is None:
                continue
            self._hits.append((disc(pt, self._hit_size()/2), key))
            state = row.get("state")
            role = "danger" if state == "RA" else "instrument.draft" if state == "TA" else "instrument.actual"
            p.setPen(pen(role, 2))
            p.setBrush(ink(role) if state in ("RA", "TA") else Qt.NoBrush)
            if state == "RA":
                p.drawRect(disc(pt, 6))
            elif state == "TA":
                p.drawEllipse(disc(pt, 6))
            else:
                p.drawPolygon(QPolygonF([polar(pt, 7, a) for a in (0, 90, 180, 270)]))
            if key == self._store.selected:
                p.setPen(pen("focus", 1.5, True))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(pt, 12))
            label(p, QRectF(pt.x()-31, pt.y()-27, 62, 18), self._altitude(row), role, "sm",
                  weight="medium")


class VesselTargetLayer(Layer):
    """AIS 与雷达跟踪目标。只用来源和编号关联选择，显式 link 才标注关联。"""

    target_selected = Signal(str, str, arguments=["source", "track_id"])
    _hosts = ("R02",)
    _title = "R03"
    _defaults = {"show_labels": True, "vector_minutes": 6}
    _limits = {"vector_minutes": (0, 1440)}

    def __init__(self):
        super().__init__()
        self._store = TargetStore("tracks")
        self._channels.gate = self._store.gate
        self._rows = {}
        self._states = {}
        self._expanded = False
        self._hits = []

    def set_targets(self, payload: TargetBatch | dict | None) -> None:
        """来源内完整替换，空列表表示本次无目标，None 移除全部来源。"""
        self._check_thread()
        now = self._now()
        if self._store.publish(payload, now):
            self._refresh(now)
            self._update()

    def targets(self):
        """返回按来源索引的只读快照。"""
        return self._store.snapshot()

    def quality(self, field: str) -> str:
        """按来源查询质量。独立过期不会替换另一来源。"""
        return self._states.get(field, "missing")

    def reset_stream(self) -> None:
        """在跳转时重置全部来源与序号。"""
        self._check_thread()
        self._store.gate.clear()
        self.set_targets(None)

    def _deadline(self, now):
        return self._store.deadline(now)

    def _refresh(self, now):
        old = self._states
        self._states = {k: self._store.state(b, now) for k, b in self._store.batches.items()}
        self._rows = self._store.rows(now)
        for key in dict.fromkeys((*old, *self._states)):
            previous = old.get(key, "missing")
            if self.quality(key) != previous:
                self.quality_changed.emit(key, previous, self.quality(key))
        return old != self._states

    def selected_target(self) -> tuple[str, str] | None:
        """取得当前选中目标的来源和编号。"""
        return self._store.selected

    def _deselect(self):
        self._store.selected = None
        self._expanded = False
        self._hits.clear()

    def select_target(self, source: str, track_id: str) -> None:
        """按复合标识同步外部选择。仅用户选择发出 target_selected。"""
        self._check_thread()
        key = source, track_id
        if key not in self._rows:
            raise KeyError(key)
        self._store.selected = key
        self._expanded = False
        self._update()

    def target_position(self, source: str, track_id: str) -> QPointF | None:
        """取得配准后可见的目标点。无本船位置时仅保留列表。"""
        row, host = self._rows.get((source, track_id)), self._host()
        if row is None or host is None or not self.is_visible():
            return None
        point = host.project_position(row.get("pos"))
        axis = host._axis()
        if point is not None and axis and hypot(*(point-axis.center).toTuple()) <= axis.radius:
            return point
        return None

    def _choose(self, key):
        if key != self._store.selected:
            self.select_target(*key)
            self.target_selected.emit(*key)
        self._host()._accessible()

    def _input(self, event):
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            for box, key in reversed(self._hits):
                if box.contains(event.position()) and key in self._rows:
                    self._choose(key)
                    return True
        if event.type() != QEvent.KeyPress:
            return False
        keys = list(self._rows)
        key = event.key()
        current = self._store.selected
        if keys and key in (Qt.Key_Up, Qt.Key_Down):
            sign = 1 if key == Qt.Key_Down else -1
            pos = keys.index(current) if current in keys else (-1 if sign == 1 else 0)
            self._choose(keys[(pos+sign) % len(keys)])
            return True
        if current and key in (Qt.Key_Enter, Qt.Key_Return, Qt.Key_Escape):
            if key == Qt.Key_Escape:
                self._deselect()
            else:
                self._expanded = True
            self._host()._accessible()
            return True
        return False

    def _report(self, key):
        row = self._rows[key]
        extra = []
        if row.get("state") in ("lost", "sleeping"):
            extra.append(self._text(row["state"]))
        if row.get("link"):
            extra.append(self._text("link") + " " + str(row["link"]))
        if self._expanded and self.selected_target() == key:
            if finite(row.get("age")):
                extra.append(f"{row['age']:g} {self._text('unit.s')}")
            if finite(row.get("speed")):
                extra.append(f"{row['speed']:g} {self._text('unit.kn')}")
        return "  ".join((*key, *extra))

    def _summary(self):
        current = self.selected_target()
        if current in self._rows:
            return self._report(current)
        return self._text("target_layer") + " " + str(len(self._rows))

    def _paint(self, p):
        host = self._host()
        axis = host._axis()
        self._hits.clear()
        for key, row in self._rows.items():
            point = self.target_position(*key)
            if point is None:
                continue
            self._hits.append((disc(point, host._hit_size()/2), key))
            lost = row.get("state") in ("lost", "sleeping")
            role = ("text.secondary" if lost else "instrument.actual" if key[0].upper()=="AIS"
                    else "text.primary")
            p.setPen(pen(role, 1.8, lost))
            p.setBrush(ink("bg.base", .7))
            course, speed = row.get("course"), row.get("speed")
            rotation = course - host._origin() if finite(course) else 0
            if not lost and finite(course) and finite(speed) and 0 <= speed <= 1e5:
                length = min(axis.radius * 2, axis.radius * speed * self._config["vector_minutes"]
                             / 60 / axis.extent)
                end = polar(point, length, rotation)
                p.drawLine(point, end)
            if key[0].upper() == "AIS":
                p.drawPolygon(QPolygonF([polar(point, 9, rotation+a) for a in (0, 140, 220)]))
            else:
                p.drawEllipse(disc(point, 6))
            if lost:
                p.drawLine(point-QPointF(6, 6), point+QPointF(6, 6))
            if self.selected_target() == key:
                p.setPen(pen("instrument.draft", 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(point, 12))
            if self._config["show_labels"] and (host.width() >= 530 or lost or self.selected_target()==key):
                label(p, QRectF(point.x()+10, point.y()-18, 100, 20), key[1], role, "sm", align=Qt.AlignLeft)
        self._list(p)

    def _list(self, p):
        host = self._host()
        _, body, side, foot = host._areas()
        current = self.selected_target()
        if side.isEmpty():
            p.fillRect(foot, ink("bg.base"))
            label(p, foot, self._summary(), "instrument.actual", "sm")
            return
        p.fillRect(side, ink("bg.base"))
        line = max(host._hit_size(), 36)
        capacity = max(1, int(side.height() / line)-1)
        head = QRectF(side.x(), side.y(), side.width(), line)
        label(p, head, self._text("target_layer") + f"  {len(self._rows)}",
              "text.primary", weight="semibold", align=Qt.AlignLeft)
        keys = list(self._rows)
        first = max(0, keys.index(current)-capacity+1) if current in keys else 0
        for i, key in enumerate(keys[first:first+capacity], 1):
            row = head.translated(0, i*line)
            if key == current:
                p.fillRect(row, ink("primary.subtle"))
            self._hits.append((row, key))
            label(p, row, self._report(key), "instrument.actual" if key == current else "text.primary",
                  "sm", align=Qt.AlignLeft, weight="medium")
        if bad := [k + " " + self._text(v) for k, v in self._states.items() if v != "valid"]:
            label(p, foot, " · ".join(bad), "text.secondary", "sm", align=Qt.AlignRight)


class BearingRangeTool(DataLayer):
    """两组可独立开关的电子方位线与活动距圈。量测只作用于视口。"""

    marker_changed = Signal(str, float, float, arguments=["key", "bearing", "radius_nm"])
    origin_changed = Signal(str, object, arguments=["key", "origin"])
    _hosts = ("R02",)
    _title = "R04"
    _fields = {"markers": "record[]"}
    _defaults = {"angle_step": 1, "distance_step_nm": .1, "movable_origin": True}
    _limits = {"angle_step": (.001, 180), "distance_step_nm": (.0001, 1e5)}

    def __init__(self):
        super().__init__()
        self._markers = {}
        self._hidden = set()
        self._current = None
        self._drag = None

    def _changed(self):
        from collections.abc import Mapping
        previous = self._current
        self._deselect()
        self._markers = {}
        for entry in sequence(self._value("markers"))[:2]:
            if not isinstance(entry, Mapping):
                continue
            key = entry.get("id")
            if (not isinstance(key, str) or not key or key in self._markers
                    or not matches("point", entry.get("origin"))
                    or not finite(entry.get("bearing")) or not finite(entry.get("radius"))
                    or not 0 <= entry["radius"] <= 1e6 or entry.get("ref") not in ("T", "R")):
                continue
            self._markers[key] = dict(entry, bearing=entry["bearing"]%360)
        self._hidden.intersection_update(self._markers)
        self._current = previous if previous in self._visible_keys() else next(iter(self._visible_keys()), None)

    def _visible_keys(self):
        return tuple(k for k in self._markers if k not in self._hidden)

    def set_marker_visible(self, key: str, visible: bool) -> None:
        """单独切换一组 EBL 和 VRM，不重置另一组。"""
        self._check_thread()
        if key not in self._markers:
            raise KeyError(key)
        if visible:
            self._hidden.discard(key)
        else:
            self._hidden.add(key)
        self._drag = None
        if self._current not in self._visible_keys():
            self._current = next(iter(self._visible_keys()), None)
        self._update()

    def markers(self) -> DataMap:
        """读取包含当前手柄调整结果的不可变副本。"""
        return DataMap(self._markers)

    def _deselect(self):
        self._current = self._drag = None

    def active_marker(self) -> str | None:
        """返回键盘当前控制的量测组编号。"""
        return self._current

    def _geometry(self, key):
        host = self._host()
        if host is None or key not in self._markers or host._axis() is None:
            return None
        entry = self._markers[key]
        origin = host.project_position(entry["origin"])
        if origin is None:
            return None
        axis = host._axis()
        angle = entry["bearing"] - host._origin()
        if entry["ref"] == "R":
            angle += host._heading()
        radius = axis.radius * entry["radius"] / axis.extent
        return origin, polar(origin, radius, angle), angle, radius

    def _edit(self, key, bearing, radius):
        target = self._markers[key]
        bearing = round(bearing%360, 8) % 360
        radius = min(1e6, max(0., round(radius, 8)))
        if (target["bearing"], target["radius"]) != (bearing, radius):
            target.update(bearing=bearing, radius=radius)
            self._update()
            self.marker_changed.emit(key, bearing, radius)

    def _move_origin(self, key, pos):
        if pos is not None and self._markers[key]["origin"] != pos:
            self._markers[key]["origin"] = pos
            self._update()
            self.origin_changed.emit(key, pos)

    def _input(self, event):
        keys = self._visible_keys()
        if not keys or not self._host().geographic_available():
            return False
        if event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Tab, Qt.Key_Backtab):
                sign = -1 if key == Qt.Key_Backtab else 1
                index = keys.index(self._current) if self._current in keys else (-1 if sign == 1 else len(keys))
                pos = index + sign
                if not 0 <= pos < len(keys):
                    self._current = None
                    return False
                self._current = keys[pos]
                return True
            if self._current is None:
                return False
            item = self._markers[self._current]
            if key == Qt.Key_Home:
                self._move_origin(self._current, self._host()._own())
            elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
                self._edit(self._current, item["bearing"] + self._config["angle_step"] * (
                    int(key == Qt.Key_Right)-int(key == Qt.Key_Left)),
                    item["radius"] + self._config["distance_step_nm"] * (
                    int(key == Qt.Key_Up)-int(key == Qt.Key_Down)))
            elif key == Qt.Key_Escape:
                self._deselect()
            else:
                return False
            return True
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            hits = []
            for k in keys:
                coords = self._geometry(k)
                if coords:
                    points = coords[:2] if self._config["movable_origin"] else (coords[1],)
                    for pt in points:
                        distance = (pt-event.position()).manhattanLength()
                        if distance <= self._host()._hit_size()*.6:
                            hits.append((distance, k != self._current, k, pt == coords[0]))
            if hits:
                _, _, self._current, self._drag = min(hits)
                return True
        if self._drag is not None and event.type() in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            if self._drag:
                self._move_origin(self._current, self._host().position_at(event.position()))
            else:
                from .._instruments.drawing import bearing_distance
                axis = self._host()._axis()
                coords = self._geometry(self._current)
                if axis and coords:
                    angle, distance = bearing_distance(coords[0], event.position())
                    bearing = angle + self._host()._origin()
                    if self._markers[self._current]["ref"] == "R":
                        bearing -= self._host()._heading()
                    self._edit(self._current, bearing, distance * axis.extent / axis.radius)
            if event.type() == QEvent.MouseButtonRelease:
                self._drag = None
            return True
        return False

    def _summary(self):
        if self._current in self._markers:
            return self._report(self._current)
        return self._text("measurement")

    def _report(self, key):
        item = self._markers[key]
        ref = self._text("ref."+item["ref"])
        return (f"{key}   {item['bearing']:05.1f}{self._text('unit.deg','°')} {ref}"
                f"   {item['radius']:.2f} {self._text('unit.NM')}")

    def _paint(self, p):
        from PySide6.QtGui import QPainterPath
        host = self._host()
        view = host._axis()
        if not view or not host.geographic_available():
            return
        _, _, side, footer = host._areas()
        boundary = QPainterPath()
        boundary.addEllipse(disc(view.center, view.radius))
        for index, key in enumerate(self._markers):
            if key in self._hidden:
                continue
            origin, handle, angle, radius = self._geometry(key)
            role = "instrument.actual" if index else "instrument.draft"
            with clipped(p, boundary):
                p.setPen(pen(role, 2 if key == self._current else 1.5, not index))
                p.setBrush(Qt.NoBrush)
                if radius < view.radius*5:
                    p.drawEllipse(disc(origin, radius))
                p.drawLine(origin, polar(origin, view.radius*3, angle))
                p.setBrush(ink(role))
                p.setPen(pen(role, 1))
                p.drawEllipse(disc(handle, 5))
                if self._config["movable_origin"]:
                    p.setBrush(ink("bg.base"))
                    p.drawRect(disc(origin, 4))
            if not side.isEmpty():
                rect = QRectF(side.x(), side.bottom()-76+index*36, side.width(), 36)
                p.fillRect(rect, ink("bg.base"))
                label(p, rect, self._report(key), role, "sm", align=Qt.AlignLeft, weight="medium")
            elif key == self._current:
                p.fillRect(footer, ink("bg.base"))
                label(p, footer, self._report(key), role, "sm")


class VesselTargetCard(DataInstrument):
    """单个船舶目标的上游观测与会遇预测。切换来源时不沿用旧预测。"""

    source_selected = Signal(str, str, arguments=["track_id", "source"])
    _title = "R05"
    _fields = {"source": "str", "track_id": "str", "bearing": "deg", "distance": "nm", "cpa": "nm?", "tcpa": "s?", "age": "s"}
    _defaults = {"time_unit": "min", "bearing_ref": "T", "digits": 2, "sources": ()}
    _limits = {"digits": (0, 5)}
    _choices = {"time_unit": ("s", "min"), "bearing_ref": ("T", "R", "M")}
    _preferred = (480, 234)
    _minimum = (240, 202)

    def __init__(self, parent=None, *, clock=None):
        self._return_source = None
        super().__init__(parent, clock=clock)

    def _changed(self, previous):
        if self._return_source and self._return_source[0] != self._value("track_id"):
            self._return_source = None

    def _validate_config(self, candidate):
        sources = candidate["sources"]
        if (type(candidate["digits"]) is not int or not isinstance(sources, tuple)
                or not all(isinstance(k, str) and k for k in sources) or len(set(sources)) != len(sources)):
            raise ValueError("请提供唯一的来源名称和整数小数位")

    def _format(self, field):
        value = self._value(field)
        if value is None:
            if field in ("cpa", "tcpa") and self.quality(field) == "missing":
                return self._text("no_prediction")
            return super()._format(field)
        if field in ("distance", "cpa"):
            return f"{value:.{self._config['digits']}f} {self._unit(field)}"
        if field == "tcpa":
            if value < 0:
                return self._text("passed")
            unit = self._config["time_unit"]
            return f"{value/(60 if unit == 'min' else 1):g} " + self._text("unit."+unit)
        if field == "bearing":
            ref = self._config["bearing_ref"]
            return f"{round(value)%360:03d}{self._unit(field)} " + self._text("ref."+ref, ref)
        return super()._format(field)

    def _switch(self, direction):
        track, source = self._value("track_id"), self._value("source")
        options = self._config["sources"]
        if not track or not source or len(options) < 2 or source not in options:
            return
        target = options[(options.index(source) + direction) % len(options)]
        if self._return_source is None:
            self._return_source = (track, source)
        self.source_selected.emit(track, target)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self._return_source and not self._details:
            original, self._return_source = self._return_source, None
            if original[1] != self._value("source"):
                self.source_selected.emit(*original)
        elif event.key() in (Qt.Key_Left, Qt.Key_Right) and not self._details:
            if not event.isAutoRepeat():
                self._switch(1 if event.key() == Qt.Key_Right else -1)
        else:
            super().keyPressEvent(event)

    def mouseReleaseEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton and event.position().y() <= self._hit_size()+8:
            self._switch(1)
        else:
            super().mouseReleaseEvent(event)

    def _draw(self, p, area):
        gap = T("layout.gutter")
        line = self._hit_size()
        head = QRectF(gap, 4, area.width()-2*gap, line)
        info = self._format("source")+"   /   "+self._format("track_id")
        age = self._name("age")+"  "+self._format("age")
        label(p, head.adjusted(0, 0, -92, 0), info, "instrument.actual", "title.sm", align=Qt.AlignLeft,
              weight="semibold")
        label(p, head, age, "text.secondary", "sm", align=Qt.AlignRight)
        p.setPen(pen("border"))
        p.drawLine(head.bottomLeft(), head.bottomRight())
        h = (area.height()-head.bottom()-4)/2
        for i, field in enumerate(("bearing", "distance", "cpa", "tcpa")):
            cell = QRectF(i%2 * area.width()/2+4, head.bottom()+i//2*h, area.width()/2-8, h)
            role = "instrument.selected" if i >= 2 else "text.primary"
            if field in ("cpa", "tcpa") and self.quality(field) == "missing":
                label(p, cell.adjusted(6, 0, -6, -h/2), self._name(field), "text.secondary", "sm",
                      align=Qt.AlignLeft)
                label(p, cell.adjusted(6, h*.4, -6, 0), self._format(field), "text.secondary",
                      align=Qt.AlignLeft)
            else:
                readout(self, p, cell, field, role=role)
