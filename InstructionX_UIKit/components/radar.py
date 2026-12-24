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
from .._instruments.model import EchoFrame, TargetBatch, ViewState, DataMap
from .._instruments.base import Instrument
from .._instruments.layers import LayerHost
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
