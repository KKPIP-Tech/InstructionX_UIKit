# -*- coding: utf-8 -*-
"""原生飞行仪表。仅依据传入的显示快照作图。"""

from __future__ import annotations

from math import cos, floor, hypot, radians, sin, tan
from collections.abc import Mapping

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainterPath, QPolygonF

from .._instruments.base import DataInstrument, PanelInstrument
from .._instruments.bands import band_text, check_bands
from .._instruments.indexed import IndexedSelection, RecordRows
from .._instruments.radios import RadioTuner
from .._instruments.intent import IntentEditor
from .._instruments.zones import zone as _zone
from .._instruments.layers import BadgeHost, ComparisonHost, DataLayer, LayerHost, VariantHost
from .._instruments.channels import finite, interval, member, sequence
from .._instruments.axis import AxisSelection
from .._instruments.airframe import AirframeOverview, origin
from .._instruments.scales import gauge, rail
from .._instruments.systems import breaker, connection, tank, valve
from .._instruments.compass import Compass
from .._instruments.drawing import arc, bearing_distance, clipped, delta, disc, ink, label, marker, pen, polar, ticks
from .._instruments.readouts import readout, split
from .._instruments.tapes import UnitTape
from .._instruments.vectors import aircraft, compass_ring, vector
from ..theme import T


class Attitude(LayerHost, DataInstrument):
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

    def _flight_face(self):
        pad = T("layout.inset.pad_x")
        return split(QRectF(self.rect()).adjusted(pad, pad, -pad, -pad), 2)[0]

    def _horizon_marks(self, face):
        """同一主方向下，新旧地平线以外的天空和地面不变。大角度换向改为完整重画。"""
        pitch, roll = (self._value(k, trusted=True) for k in self._fields)
        size = min(face.width(), face.height())
        if pitch is None or roll is None or size < 280:
            return None, ()
        center = face.center()
        # 在最近的 90° 方向下取包围盒，避免坡度接近直角时使用无界的正切。
        quadrant = round((roll % 360)/90)
        tilt = radians((roll % 360) - quadrant*90)
        span = face.height() if quadrant % 2 else face.width()
        half = span*.5
        offset = pitch*(size/44)/cos(tilt)
        amplitude = abs(tan(tilt))*half + size*.012 + 5
        low, high = offset-amplitude, offset+amplitude
        if quadrant % 4 in (2, 3):
            low, high = -high, -low
        # 俯仰梯刻度、两端文字与坡度指针。横滚时取旋转后的投影。
        x, y = size*.16+40, size*.29+16
        a = radians(roll % 360)
        w, h = abs(cos(a))*x+abs(sin(a))*y, abs(sin(a))*x+abs(cos(a))*y
        areas = [QRectF(center.x()-w, center.y()-h, 2*w, 2*h)]
        # 与中心合并，俯仰跨越大角度时两条地平线之间同样需要换色。
        half_width = (face.width() if quadrant % 2 else face.height())*.5
        lo = max(-half_width, min(0, low))
        hi = min(half_width, max(0, high))
        if quadrant % 2:
            areas.append(QRectF(center.x()+lo, face.top(), hi-lo, span))
        else:
            areas.append(QRectF(face.left(), center.y()+lo, span, hi-lo))
        if self._config["show_bank_scale"]:
            areas.append(disc(polar(center, size*.365, -roll % 360), size*.052+3))
        return quadrant % 4, areas

    def _update_data(self):
        if not self._running() or self._layers:
            self._update_marks(None)
            return
        pad = T("layout.inset.pad_x")
        face, cells, _ = split(QRectF(self.rect()).adjusted(pad, pad, -pad, -pad), 2)
        quadrant, areas = self._horizon_marks(face)
        if areas:
            self._update_marks(quadrant, *areas, *cells)
        else:
            self._update_marks(None)

    def _horizon(self, p, face, pitch, roll, *, circular=False):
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
        width = max(1.5, size * .009)
        # 遮罩外的端点也参与旋转描边。圆面取半径，矩形取半对角线，圆头留在裁剪区外。
        limit = (size if circular else edge)*.5 + width + 2
        if abs(y) <= limit:
            p.setPen(pen("instrument.horizon", width))
            p.drawLine(QPointF(-limit, y), QPointF(limit, y))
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


class Airspeed(VariantHost, DataInstrument):
    """指示空速。只绘制宿主提供的速度区间，允许襟翼区间与正常区间重叠。"""

    _title = "A01"
    _variant_key = "mach_readout"

    def _variant_class(self):
        return MachReadout

    _fields = {"ias": "kt"}
    _defaults = {"speed_bands": (), "max_kt": 200, "face": "dial", "unit": "kt"}
    _limits = {"max_kt": (.01, 1e6)}
    _choices = {"face": ("dial", "tape"), "unit": ("kt", "km/h")}
    _band_roles = ("text.primary", "success", "warning", "danger", "instrument.actual")

    def __init__(self, parent=None, *, clock=None):
        self._band = None
        super().__init__(parent, clock=clock)

    def _validate_config(self, candidate):
        bands = candidate["speed_bands"]
        if not isinstance(bands, tuple) or len(bands) > 16:
            raise ValueError("请提供至多 16 个速度区间")
        for band in bands:
            if (not isinstance(band, Mapping) or not isinstance(band.get("name"), str)
                    or not finite(band.get("low")) or not finite(band.get("high"))
                    or not 0 <= band["low"] <= band["high"] <= candidate["max_kt"]
                    or band.get("role", "success") not in self._band_roles):
                raise ValueError("速度区间需要名称、有序端点和支持的语义色")

    def _configured(self, previous):
        self._band = None
        self._accessible()

    def _speed(self, value):
        return value if self._config["unit"] == "kt" else round(value*1.852, 1)

    def _format(self, field):
        value = self._value(field)
        flag = "" if value is None else "↑ " if value > self._config["max_kt"] else "↓ " if value < 0 else ""
        if value is not None and self._config["unit"] == "km/h":
            return flag+f"{self._speed(value):g} "+self._text("unit.km/h", "km/h")
        return flag + super()._format(field)

    def _layout(self):
        rect = QRectF(self.rect()).adjusted(10, 10, -10, -10)
        tape = self._config["face"] == "tape" or self.width() < 224 or self.height() < 156
        face = rect.adjusted(0, 0, -min(224, rect.width() * .4), 0) if self.width() >= 438 else rect
        return rect, face, tape

    def _angle(self, value):
        return -126 + 252 * min(1., max(0., value / self._config["max_kt"]))

    def _band_text(self, i):
        b = self._config["speed_bands"][i]
        low, high = self._speed(b["low"]), self._speed(b["high"])
        limits = f"{low:g}–{high:g}" if low != high else f"{low:g}"
        return f"{b['name']}  {limits}"

    def _select(self, index):
        if self._variant() is not None:
            self._band = None
            return
        if self._band != index:
            self._band = index
            self.setAccessibleDescription(self._summary() + (
                " · " + self._band_text(index) if index is not None else ""))
            self.update()

    def mouseMoveEvent(self, event):
        rect, face, tape = self._layout()
        point, index = event.position(), None
        direction, dist = bearing_distance(face.center(), point)
        radius = min(face.width(), face.height()) / 2 - 8
        for i, band in enumerate(self._config["speed_bands"]):
            low, high = band["low"], band["high"]
            if tape:
                position = (point.x() - rect.left()) * self._config["max_kt"] / max(1, rect.width())
                if low <= position <= high:
                    index = i
            elif (abs(radius - dist - 4 * (i % 2)) <= self._hit_size() / 2 and
                  self._angle(low) - 2 <= (direction + 180) % 360 - 180 <= self._angle(high) + 2):
                index = i
        self._select(index)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._select(None)
        super().leaveEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if self._config["speed_bands"]:
            self._select(0)

    def focusOutEvent(self, event):
        self._select(None)
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        n = len(self._config["speed_bands"])
        if not self._details and n and event.key() in (Qt.Key_Left, Qt.Key_Right):
            self._select(((self._band or 0) + (1 if event.key() == Qt.Key_Right else -1)) % n)
        else:
            super().keyPressEvent(event)

    def _update_data(self):
        rect, face, tape = self._layout()
        if tape or face.height() < 200 or face.width() < 200:
            self._update_marks(None)
            return
        c = face.center()
        r = min(face.width(), face.height()) / 2 - 8
        speed = self._value("ias")
        tip = c if speed is None else polar(c, r*.87, self._angle(speed))
        needle = QRectF(c, tip).normalized().adjusted(-8, -8, 8, 8)
        value = QRectF(c.x()-r*.64-4, c.y()+r*.17-6, 1.28*r+8, 42)
        if rect != face:
            step = min(48, rect.height() / (len(self._config["speed_bands"])+2))
            y = rect.center().y() - step*len(self._config["speed_bands"])/2
            side = QRectF(face.right(), y-6, rect.right()-face.right(), step+12)
            self._update_marks(self._band, needle, value, side)
        else:
            self._update_marks(self._band, needle, value)

    def _draw(self, p, area):
        rect, face, tape = self._layout()
        bands = self._config["speed_bands"]
        upper = self._config["max_kt"]
        speed = self._value("ias")
        value = self._format("ias") if speed is not None else self._text(self.quality("ias"))
        if self.quality("ias") == "suspect":
            value += " · " + self._text("suspect")
        if tape:
            y = rect.center().y()
            x = lambda v: rect.left() + rect.width() * min(1, max(0, v/upper))
            p.setPen(pen("border.strong", 3))
            p.drawLine(QPointF(x(0), y), QPointF(x(upper), y))
            for i, b in enumerate(bands):
                p.setPen(pen(b.get("role", "success"), 4))
                line = y - 6 * (i % 2)
                p.drawLine(QPointF(x(b["low"]), line), QPointF(x(b["high"]), line))
            if speed is not None:
                marker(p, QPointF(x(speed), y), 180, 5, 6)
            label(p, QRectF(rect.x(), y-48, rect.width(), 30), self._text("ias")+"  "+value,
                  "text.primary", "title.sm", weight="semibold")
            note = self._band_text(self._band) if self._band is not None else f"0 — {self._speed(upper):g}"
            label(p, QRectF(rect.x(), y+16, rect.width(), 28), note, "text.secondary", "sm")
            return
        c = face.center()
        r = min(face.width(), face.height()) / 2 - 8
        if r < 10:
            return
        self._static.base(p, self, self._band, lambda painter: self._dial(painter, c, r, upper, bands))
        self._needle(p, c, r, speed, value, rect, face, bands)

    def _dial(self, p, c, r, upper, bands):
        p.setPen(pen("border.strong"))
        p.setBrush(ink("bg.muted"))
        p.drawEllipse(disc(c, r+4))
        ticks(p, c, r-10, -126, 252, 40, 4, length=r*.105, minor=r > 92)
        for i in range(0, 11, 1 if r > 100 else 2):
            v = i*upper/10
            pt = polar(c, r*.68, self._angle(v))
            label(p, QRectF(pt.x()-21, pt.y()-10, 42, 20), f"{self._speed(v):g}", "text.secondary", "sm")
        for i, b in enumerate(bands):
            role = b.get("role", "success")
            start, stop = self._angle(b["low"]), self._angle(b["high"])
            if stop == start:
                p.setPen(pen(role, 3))
                p.drawLine(polar(c, r-13, start), polar(c, r+4, start))
            else:
                arc(p, c, r-5*(i % 2), start, stop-start, role, 5 if self._band == i else 3)

    def _needle(self, p, c, r, speed, value, rect, face, bands):
        if speed is not None:
            p.setPen(pen("instrument.actual", 3))
            p.drawLine(c, polar(c, r*.87, self._angle(speed)))
            p.setBrush(ink("instrument.actual"))
            p.drawEllipse(disc(c, 4))
        label(p, QRectF(c.x()-r*.64, c.y()+r*.17, 1.28*r, 30), value, "instrument.actual",
              "title.md" if r < 140 else "display", weight="semibold")
        label(p, QRectF(c.x()-r*.72, c.y()+r*.58, 1.44*r, 22), self._text("ias"),
              "text.secondary", "sm", weight="semibold")
        if rect != face:
            side = QRectF(face.right()+8, rect.top(), rect.right()-face.right()-8, rect.height())
            step = min(48, side.height() / (len(bands)+2))
            top = side.center().y() - step*(len(bands)+2)/2
            box = QRectF(side.left(), top, side.width(), step)
            label(p, box, self._name("ias"), "text.secondary", align=Qt.AlignLeft)
            label(p, box.translated(0, step), value, "instrument.actual", "title.lg",
                  weight="semibold", align=Qt.AlignLeft)
            for i, b in enumerate(bands):
                row = box.translated(0, step*(i+2))
                if self._band == i:
                    p.fillRect(row, ink("primary.subtle"))
                p.setPen(pen(b.get("role", "success"), 3))
                mid = row.center().y()
                p.drawLine(QPointF(row.x()+4, mid), QPointF(row.x()+20, mid))
                label(p, row.adjusted(28, 0, 0, 0), self._band_text(i), align=Qt.AlignLeft)
        elif self._band is not None:
            strip = QRectF(rect.x(), rect.bottom()-22, rect.width(), 22)
            p.fillRect(strip, ink("bg.elevated"))
            label(p, strip, self._band_text(self._band), scale="sm")


class BaroAltitude(BadgeHost, UnitTape):
    """气压高度带。压力显示换算不会影响原始高度和设定模式。"""

    pressure_unit_changed = Signal(str, arguments=["unit"])
    _title = "A03"
    _fields = {"altitude": "ft", "pressure_mode": "str", "pressure_setting": "hpa"}
    _defaults = {"tick_ft": 100, "pressure_unit": "hPa"}
    _limits = {"tick_ft": (1, 1e6)}
    _choices = {"pressure_unit": ("hPa", "inHg")}
    _unit_option = "pressure_unit"
    _unit_signal = "pressure_unit_changed"
    _count = 3

    def _layout(self):
        return super()._layout(self._value_band())

    def _format(self, field):
        value = self._value(field)
        if value is None or field != "pressure_setting":
            return super()._format(field)
        unit = self._config["pressure_unit"]
        number = f"{value / 33.8638866667:.2f}" if unit == "inHg" else f"{value:g}"
        return number + " " + self._text("unit."+unit)

    def _draw(self, p, area):
        face, cells, wide = self._layout()
        altitude = self._value("altitude")
        if not face.isEmpty():
            x, y = face.x() + face.width()*.52, face.center().y()
            p.fillRect(QRectF(face.left(), face.top(), x-face.left(), face.height()), ink("bg.muted"))
            if altitude is not None:
                tick = self._config["tick_ft"]
                scale = max(24, face.height() / 5)
                center = floor(altitude / tick)
                with clipped(p, face):
                    for i in range(-4, 5):
                        base = (center + i)*tick
                        pos = y - (base - altitude) / tick * scale
                        for j in range(5):
                            line = pos - scale*j/5
                            p.setPen(pen("text.secondary", 1.5 if j == 0 else 1))
                            p.drawLine(QPointF(x-(24 if j == 0 else 12), line), QPointF(x, line))
                        label(p, QRectF(face.x(), pos-12, x-face.x()-30, 24),
                              f"{base:g}", "text.primary", "md", align=Qt.AlignRight, weight="medium")
                self._pointer(p, x, y, face.right()-3, f"{altitude:g}")
                label(p, QRectF(x+8, y-52, face.right()-x-8, 24), self._unit("altitude"), "text.secondary")
            else:
                label(p, face, self._text(self.quality("altitude")))
        for k, box in zip(self._fields, cells):
            readout(self, p, box, k, wide=wide,
                    role="instrument.actual" if k == "altitude" else "text.primary")


class VerticalSpeed(LayerHost, UnitTape):
    """垂直速度。中线固定，换算以原始 ft/min 为准。"""

    unit_changed = Signal(str, arguments=["unit"])
    _title = "A06"
    _fields = {"vertical_speed": "ft_min", "selected_rate": "ft_min?"}
    _defaults = {"span": 2000, "display_unit": "ft/min", "tick": 500}
    _limits = {"span": (.1, 1e7), "tick": (.01, 1e7)}
    _choices = {"display_unit": ("ft/min", "m/s")}
    _unit_option = "display_unit"
    _unit_signal = "unit_changed"

    def _validate_config(self, candidate):
        if not 1 <= candidate["span"] / candidate["tick"] <= 100:
            raise ValueError("半量程需包含 1 到 100 个分度")

    def _layout(self):
        face, cells, wide = super()._layout()
        if face.isEmpty() and any(v.is_visible() and v._title == "R07" and v.is_active()
                                  for v in self.layers()):
            cell = cells[0]
            h = (cells[-1].bottom()-32)/len(cells)
            cells = [QRectF(cell.x(),32+i*h,cell.width(),h) for i in range(len(cells))]
        return face, cells, wide

    def _number(self, raw):
        if self._config["display_unit"] == "m/s":
            return f"{raw * .00508:+.2f}" if raw else "0"
        return f"{raw:+g}" if raw else "0"

    def _format(self, field):
        value = self._value(field)
        if value is None:
            return super()._format(field)
        flag = ("↑ " if value > 0 else "↓ ") if abs(value) > self._config["span"] else ""
        unit = self._config["display_unit"]
        return flag + self._number(value) + " " + self._text("unit."+unit)

    def _update_data(self):
        face, cells, wide = self._layout()
        if not wide or face.width() < 160 or face.height() <= 108:
            self._update_marks(None)
            return
        span = self._config["span"]
        y, r = face.center().y(), face.height()/2-18
        regions = list(cells)
        for field in ("vertical_speed", "selected_rate"):
            if (value := self._value(field)) is not None:
                pos = y - r * min(1, max(-1, value / span))
                regions.append(QRectF(face.left(), pos-24, face.width(), 48))
        self._update_marks(face, *regions)

    def _scale_marks(self, p, face, x, y, r, span, tick):
        p.fillRect(QRectF(x-16, y-r-4, 32, 2*r+8), ink("bg.muted"))
        p.setPen(pen("instrument.grid"))
        p.drawLine(QPointF(x, y-r), QPointF(x, y+r))
        for i in range(-floor(span/tick*2), floor(span/tick*2)+1):
            pos = y - r * i*.5 * tick/span
            length = 15 if i % 2 == 0 else 8
            p.setPen(pen("text.primary" if not i else "text.secondary", 2 if not i else 1))
            p.drawLine(QPointF(x-length, pos), QPointF(x+length, pos))
            every = max(1, int(22 * span / (r*tick)) + 1)
            if i % (every*2) == 0:
                label(p, QRectF(face.left(), pos-11, x-face.left()-39, 22),
                      self._number(i*.5*tick), "text.secondary", "sm", align=Qt.AlignRight)

    def _draw(self, p, area):
        face, cells, wide = self._layout()
        if not face.isEmpty() and face.height() > 54:
            x = face.left() + face.width()*.43
            y, r = face.center().y(), face.height()/2-18
            span, tick = self._config["span"], self._config["tick"]
            self._static.base(p, self, face, lambda q: self._scale_marks(q, face, x, y, r, span, tick))
            for field, direction in (("vertical_speed", 1), ("selected_rate", -1)):
                value = self._value(field)
                if value is not None:
                    pos = y - r * min(1, max(-1, value / span))
                    if direction > 0:
                        self._pointer(p, x+16, pos, face.right()-4, self._number(value))
                    else:
                        marker(p, QPointF(x, pos), 270, 16, 6, hollow=True)
        for i, (field, box) in enumerate(zip(self._fields, cells)):
            readout(self, p, box, field, wide=wide, role="instrument.selected" if i else "instrument.actual")


class TurnCoordinator(DataInstrument):
    """转弯协调仪。指示量、侧滑和速率来自相互独立的输入。"""

    _title = "A04"
    _fields = {"turn_indication": "float?", "slip": "float?", "turn_rate": "deg_s?"}
    _defaults = {"face": "auto", "turn_span": 1., "slip_span": 1., "rate_span": 3.}
    _choices = {"face": ("auto", "aircraft", "rate")}
    _limits = {"slip_span": (.001, 1e6), "turn_span": (.001, 1e6), "rate_span": (.001, 1e6)}

    def display_mode(self) -> str:
        """自动模式在没有协调仪指示量时保留独立的速率刻度。"""
        key = self._config["face"]
        if key == "auto":
            return "rate" if self._value("turn_indication") is None else "aircraft"
        return key

    def _format(self, field):
        value = self._value(field)
        if value is None:
            return super()._format(field)
        return f"{value:+g} {self._unit(field)}".strip()

    def _describe(self, field):
        value = self._value(field)
        result = super()._describe(field)
        if value is None:
            return result
        side = "centered" if value == 0 else "right" if value > 0 else "left"
        return result + " " + self._text(side)

    def _fraction(self, field, span):
        raw = self._value(field)
        if raw is not None:
            return min(1., max(-1., raw / self._config[span]))
        return None

    def _layout(self):
        face, cells, wide = split(QRectF(self.rect()).adjusted(8, 8, -8, -8), 3)
        c = QPointF(face.center().x(), face.top()+face.height()*.41)
        return c, min(face.width()*.39, face.height()*.47), cells, wide

    def _update_data(self):
        c, r, cells, _ = self._layout()
        if r < 100:
            self._update_marks(None)
            return
        # 最大转角为 20°。两翼、速率指针和侧滑球均限制在各自的表带内。
        wings = QRectF(c.x()-.9*r, c.y()-.4*r, 1.8*r, .8*r)
        ball = self._fraction("slip", "slip_span")
        if ball is not None:
            point = polar(c-QPointF(0, r*.52), r*1.42, 180-30*ball)
            slip = disc(point, r*.075+4)
        else:
            slip = QRectF(c.x()-64, c.y()+r*.9-14, 128, 28)
        self._update_marks(None, wings, slip, *cells)

    def _scale_marks(self, p, c, r):
        for i, role in ((-1, "left"), (1, "right")):
            a = 90*i
            arc(p, c, r, a-26, 52, "border.strong", 2)
            p.setPen(pen("text.primary", max(1.5, r*.02)))
            for j in (-1, 0, 1):
                angle = a + j*20
                p.drawLine(polar(c, r*.91, angle), polar(c, r*1.04, angle))
            pt = polar(c, r*1.13, a)
            label(p, QRectF(pt.x()-22, pt.y()-10, 44, 20), self._text(role), scale="sm")

    def _slip_track(self, p, origin, curve, r):
        arc(p, origin, curve, 148, 64, "border.strong", max(8, r*.16))
        p.setPen(pen("text.secondary", 1.5))
        for deg in (175, 185):
            p.drawLine(polar(origin, curve-r*.10, deg), polar(origin, curve+r*.10, deg))

    def _background(self, p, c, r):
        self._scale_marks(p, c, r)
        self._slip_track(p, c-QPointF(0, r*.52), r*1.42, r)

    def _draw(self, p, area):
        c, r, cells, wide = self._layout()
        if r > 10:
            if r >= 100:
                self._static.base(p, self, (c, r), lambda q: self._background(q, c, r))
            else:
                self._scale_marks(p, c, r)
            if self.display_mode() == "aircraft":
                value = self._fraction("turn_indication", "turn_span")
                if value is not None:
                    p.save()
                    p.translate(c)
                    p.rotate(20 * value)
                    p.setPen(pen("instrument.actual", max(2, r*.035)))
                    p.drawLine(QPointF(-r*.82, 0), QPointF(r*.82, 0))
                    p.drawLine(QPointF(), QPointF(0, -r*.32))
                    p.drawLine(QPointF(-r*.16, -r*.3), QPointF(r*.16, -r*.3))
                    p.setBrush(ink("instrument.actual"))
                    p.drawEllipse(disc(QPointF(), r*.08))
                    p.restore()
            else:
                value = self._fraction("turn_rate", "rate_span")
                p.setPen(pen("text.secondary"))
                p.drawLine(QPointF(c.x()-.86*r, c.y()), QPointF(c.x()+.86*r, c.y()))
                for i in range(-6, 7):
                    mid = c.x()+i*r*.14
                    h = 7 if i % 3 == 0 else 4
                    p.drawLine(QPointF(mid, c.y()-h), QPointF(mid, c.y()+h))
                if value is not None:
                    marker(p, c+QPointF(r*.84*value, 0), 0, 8)
            ball = self._fraction("slip", "slip_span")
            origin = c - QPointF(0, r*.52)
            curve = r*1.42
            if r < 100:
                self._slip_track(p, origin, curve, r)
            if ball is not None:
                p.setPen(pen("text.primary", 1.4))
                p.setBrush(ink("instrument.draft"))
                p.drawEllipse(disc(polar(origin, curve, 180-30*ball), max(4, r*.075)))
            else:
                point = polar(origin, curve, 180)
                label(p, QRectF(point.x()-60, point.y()-10, 120, 20), self._text(self.quality("slip")))
        for key, cell in zip(("turn_rate", "turn_indication", "slip"), cells):
            readout(self, p, cell, key, wide=wide, role="instrument.draft" if key == "slip" else "instrument.actual")


def _course_fraction(view):
    deviation, full, unit = (view._value(k, trusted=True) for k in ("deviation", "full", "unit"))
    if (deviation is None or not full or full <= 0 or not unit or not view._value("source", trusted=True)
            or view._value("course", trusted=True) is None
            or view._value("flag", trusted=True) in (None, "", "OFF", "INVALID")):
        return None
    for field in ("deviation", "full"):
        declared = view._channels.readings[field].unit
        if declared and declared != unit and {unit, declared} != {"deg", "°"}:
            return None
    return deviation / full


class HSI(Compass):
    """水平态势指示器。偏差单位与满偏量由同一导航源提供，航向独立。"""

    _title = "A07"
    _fields = {"heading": "deg", "course": "deg", "source": "str", "deviation": "float", "full": "float", "unit": "str", "flag": "str", "reference": "str"}
    _defaults = {"dot_count": 2, "show_course_tail": True}
    _limits = {"dot_count": (1, 10)}
    _second = "course"
    _preferred = (552, 306)
    _minimum = (236, 244)

    def _validate_config(self, candidate):
        if type(candidate["dot_count"]) is not int:
            raise ValueError("偏差点数需要为整数")

    def _nav(self):
        return bool(self._value("source", trusted=True))

    def angle_difference(self) -> float | None:
        """同基准且导航源有效时，返回航道相对于机头的角度。"""
        return super().angle_difference() if self._nav() else None

    def deviation_fraction(self) -> float | None:
        """读取有符号的满偏比例。数值不截断，仅活动杆停在满偏位置。"""
        return _course_fraction(self) if self.angle_difference() is not None else None

    def _summary(self):
        return DataInstrument._summary(self)

    def _format(self, field):
        value = self._value(field)
        if field in ("deviation", "full") and value is not None:
            unit = self._value("unit") or self._text("blank")
            suffix = self._text("unit.deg", "°") if unit in ("deg", "°") else " " + unit
            return (f"{value:+g}" if field == "deviation" else f"{value:g}") + suffix
        return super()._format(field)

    def _layout(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        wide = area.width() >= 422
        if wide:
            edge = min(area.height(), area.width()*.55)
            face = QRectF(area.x(), area.center().y()-edge/2, edge, edge)
            data = area.adjusted(edge+gap, 0, 0, 0)
            face = face.adjusted(0, 0, 0, -24)
        else:
            face = area.adjusted(0, 0, 0, -114)
            data = area.adjusted(0, area.height()-112, 0, 0)
        top = min(44., data.height()*.22)
        text = data.adjusted(0, top, 0, 0)
        w, h = text.width()/2, text.height()/2
        cells = [QRectF(text.x()+i%2*w, text.y()+i//2*h, w, h) for i in range(4)]
        return face, cells, wide, face.center(), min(face.width(), face.height())/2-6, False

    def _body(self, p, center, radius, partial):
        super()._body(p, center, radius*.58, False)

    def _other(self, p, center, radius, angle):
        fraction = self.deviation_fraction()
        p.save()
        p.translate(center)
        p.rotate(angle)
        role = "instrument.actual"
        p.setPen(pen(role, max(2, radius*.03)))
        p.drawLine(QPointF(0, -radius*.38), QPointF(0, -radius*.62))
        if self._config["show_course_tail"]:
            p.drawLine(QPointF(0, radius*.38), QPointF(0, radius*.62))
        marker(p, QPointF(), 180, -radius*.67, max(3., radius*.044), role=role)
        count = self._config["dot_count"]
        p.setBrush(Qt.NoBrush)
        p.setPen(pen("text.primary", 1.4))
        span = radius*.46
        for i in range(-count, count+1):
            if i:
                p.drawEllipse(disc(QPointF(i*span/count, 0), min(3.5, span/count*.23)))
        if fraction is not None:
            x = max(-1., min(1., fraction))*span
            p.setPen(pen(role, max(2, radius*.03)))
            p.drawLine(QPointF(x, -radius*.32), QPointF(x, radius*.32))
            if abs(fraction) > 1:
                marker(p, QPointF(x, 0), 270 if fraction > 0 else 90, -6, 4, role=role)
        p.restore()

    def mouseMoveEvent(self, event):
        face, cells, _, center, radius, _ = self._layout()
        angle = self._other_angle()
        amount = self.deviation_fraction()
        over = cells[1].contains(event.position())
        if amount is not None and angle is not None:
            offset = max(-1., min(1., amount))*radius*.46
            bar = polar(center, offset, angle+90)
            relative = event.position()-bar
            cross = QPointF.dotProduct(relative, polar(QPointF(), 1, angle+90))
            along = QPointF.dotProduct(relative, polar(QPointF(), 1, angle))
            over |= abs(cross) <= self._hit_size()/2 and abs(along) <= radius*.32 + self._hit_size()/2
        if self._hover != over:
            self._hover = over
            self.update()
        DataInstrument.mouseMoveEvent(self, event)

    def _draw(self, p, area):
        face, cells, wide, center, radius, _ = self._layout()
        expanded = (self._hover or self.hasFocus()) and self.deviation_fraction() is not None
        if radius > 10:
            with clipped(p, face):
                self._draw_card(p, center, radius, False)
        state = self.quality("source")
        source = self._value("source") if self._nav() else self._text("invalid" if state == "valid" else state)
        flag = self._value("flag", trusted=True) if self._nav() else None
        if self._nav() and self._ref("heading") != self._ref("course"):
            flag = self._text("ref_mismatch")
        first = cells[0]
        head = QRectF(first.x(), T("layout.inline.gap") if wide else face.bottom()+2,
                      first.width()*2, min(44., first.height()*.56))
        p.fillRect(head, ink("primary.subtle" if self._nav() else "warning.subtle"))
        label(p, head, self._name("source")+"  "+source+"    "+(flag or self._text("blank")),
              weight="semibold")
        for field, cell in zip(("heading", "course", "deviation", "full"), cells):
            value = None
            if not self._nav() and field != "heading":
                value = self._text("blank")
            elif field == "deviation" and self.deviation_fraction() is None:
                value = self._text("invalid")
            elif field == "full" and (self._value("full") or 0) <= 0:
                value = self._text("invalid")
            readout(self, p, cell, field, wide=wide, value=value,
                    role="instrument.actual" if field in ("course", "deviation") else "text.primary",
                    selected=(self._hover or self.hasFocus()) and field == "full")
        if expanded and wide:
            tip = QRectF(face.x(), face.bottom()+1, face.width(), 22)
            p.fillRect(tip, ink("bg.elevated", .94))
            label(p, tip, source+" · "+self._name("full")+" ±"+self._format("full"), scale="sm")


class FlightDirector(DataLayer):
    """姿态上的只读指令杆。宿主实测姿态、指令与输入质量分别验证。"""

    _title = "A08"
    _hosts = ("A02", "B02")
    _fields = {"pitch_cmd": "deg", "roll_cmd": "deg", "pitch": "deg", "roll": "deg", "active": "bool", "mode": "str"}
    _defaults = {"style": "crossbars", "pitch_gain": 4, "roll_gain": 2}
    _limits = {"pitch_gain": (.01, 1000), "roll_gain": (.01, 1000)}
    _choices = {"style": ("crossbars", "vbar")}

    def command_offsets(self) -> tuple[float, float] | None:
        """返回相对指令的横纵逻辑像素位移。正向为右与下，最终绘制限制在姿态区域内。"""
        host = self._host()
        if host is None or not self._value("active") or not self._value("mode"):
            return None
        attitude = host if host._title == "A02" else host.instrument("attitude")
        if any(attitude._value(k, trusted=True) is None for k in ("pitch", "roll")):
            return None
        pitch, roll, target, bank = (self._value(k) for k in ("pitch", "roll", "pitch_cmd", "roll_cmd"))
        if None in (pitch, roll, target, bank):
            return None
        return (delta(bank, roll)*self._config["roll_gain"], (pitch-target)*self._config["pitch_gain"])

    def _status(self):
        if self._value("active") is False:
            return self._text("fd_off")
        for field in ("active", "mode", "pitch_cmd", "roll_cmd", "pitch", "roll"):
            if self._value(field) is None:
                return self._text(self.quality(field))
        if self.command_offsets() is None:
            return self._text("invalid")
        return self._value("mode")

    def _summary(self):
        fields = [self._text("title", self._text(self._title)), self._status()]
        if self.command_offsets() is not None:
            for key in ("pitch_cmd", "roll_cmd"):
                fields.append(self._text(key, self._text("A08."+key))+" "+self._command(key))
        return " · ".join(fields)

    def _command(self, key):
        return f"{self._value(key):+g}" + self._text("unit.deg", "°")

    def _paint(self, p):
        host = self._host()
        if host._title == "B02" and host._compact():
            return
        rect = host._flight_face()
        if rect.isEmpty():
            return
        center = rect.center()
        size = min(rect.width(), rect.height())
        offsets = self.command_offsets()
        with clipped(p, rect):
            if offsets is not None:
                x, y = (max(-size*.22, min(size*.22, v)) for v in offsets)
                p.save()
                p.translate(center)
                for role, factor in (("instrument.outline", .026), ("instrument.selected", .014)):
                    p.setPen(pen(role, max(2, size*factor)))
                    if self._config["style"] == "crossbars":
                        p.drawLine(QPointF(x, -size*.27), QPointF(x, size*.27))
                        p.drawLine(QPointF(-size*.17, y), QPointF(size*.17, y))
                    else:
                        p.drawPolyline(QPolygonF([QPointF(x-size*.17, y+size*.09),
                                                 QPointF(x, y), QPointF(x+size*.17, y+size*.09)]))
                p.restore()
            width = min(rect.width(), 118)
            rect = QRectF(rect.left()+4, rect.top()+4, width-8, 24)
            if host._title == "B02":
                rect.moveCenter(QPointF(center.x(), rect.center().y()))
            p.fillRect(rect, ink("bg.base", .96))
            label(p, rect, self._status(), "instrument.selected" if offsets else "text.primary",
                  "sm", weight="semibold")
            if size >= 222 and host._title == "A02" and offsets is not None:
                for i, key in enumerate(("pitch_cmd", "roll_cmd"), 1):
                    row = rect.translated(0, i*24)
                    p.fillRect(row, ink("bg.base", .96))
                    label(p, row, self._text(key, self._text("A08."+key))+" "+self._command(key),
                          "instrument.selected", "sm")


class FlightModeAnnunciator(DataInstrument):
    """各轴生效槽和预位槽独立显示。只报告从一个有效模式到另一个有效模式的切换。"""

    mode_changed = Signal(str, str, str, arguments=["axis", "old", "new"])
    _title = "A09"
    _fields = {"thrust": "str", "lateral": "str", "vertical": "str", "ap": "str", "lat_arm": "str?", "vert_arm": "str?", "thrust_arm": "str?"}
    _defaults = {"highlight_ms": 2500, "show_armed": True}
    _limits = {"highlight_ms": (0, 60000)}
    _axes = (("thrust", "thrust_arm"), ("lateral", "lat_arm"), ("vertical", "vert_arm"), ("ap", None))
    _preferred = (680, 168)
    _minimum = (224, 178)

    def __init__(self, parent=None, *, clock=None):
        self._active_modes = {}
        self._highlights = {}
        self._reduced = False
        super().__init__(parent, clock=clock)

    def set_reduced_motion(self, reduced: bool) -> None:
        """减少动效时保留静态变更框，下一次变化清除旧框。"""
        self._check_thread()
        self._reduced = bool(reduced)
        self._schedule(self._now())
        self.update()

    def _configured(self, previous):
        if self._config["highlight_ms"] != previous["highlight_ms"]:
            self._highlights.clear()
            self._schedule(self._now())

    def _changed(self, previous):
        now = self._now()
        current = {key: self._value(key, trusted=True) for key, _ in self._axes}
        changes = [(key, self._active_modes[key], value) for key, value in current.items()
                   if value and self._active_modes.get(key) and value != self._active_modes[key]]
        self._active_modes = current
        if changes and self._reduced:
            self._highlights.clear()
        self._highlights = {k: v for k, v in self._highlights.items() if current[k]}
        for key, old, new in changes:
            if self._config["highlight_ms"] > 0:
                self._highlights[key] = now+self._config["highlight_ms"]/1000
            self.mode_changed.emit(key, old, new)

    def _schedule(self, now):
        super()._schedule(now)
        if self._reduced or not self._highlights:
            return
        before = len(self._highlights)
        self._highlights = {k: end for k, end in self._highlights.items() if end > now}
        if len(self._highlights) < before:
            self.update()
        if self._running() and self._highlights:
            delay = max(1, round((min(self._highlights.values())-now)*1000))
            if not self._expiry.isActive() or self._expiry.remainingTime() > delay:
                self._expiry.start(delay)

    def _format(self, field):
        value = self._value(field)
        return self._text("mode."+value, value) if value else super()._format(field)

    def _draw(self, p, area):
        gap = T("layout.inline.gap")
        inner = area.adjusted(gap, gap, -gap, -gap)
        cols = 4 if inner.width() >= 416 else 2
        block_h = inner.height()/(4//cols)
        rows = 3 if self._config["show_armed"] else 2
        h = block_h/rows
        title = max(46., min(90., inner.width()*.21))
        w = (inner.width()-title)/cols
        for index, (key, arm) in enumerate(self._axes):
            x, y = inner.x()+title+index%cols*w, inner.y()+index//cols*block_h
            if index%cols == 0:
                for i, state in enumerate(("engaged", "armed")[:rows-1], 1):
                    label(p, QRectF(inner.x(), y+i*h, title, h), self._text(state),
                          "text.secondary", "sm", weight="medium")
            head = QRectF(x, y, w, h)
            label(p, head, self._name(key), "text.secondary", "sm", weight="medium")
            for i, field in enumerate((key, arm)[:rows-1], 1):
                box = head.translated(0, i*h)
                if i == 1:
                    p.fillRect(box, ink("bg.muted"))
                p.setPen(pen("border"))
                p.drawLine(box.topLeft(), box.bottomLeft())
                if field and field in self._highlights:
                    p.setPen(pen("instrument.actual", 2))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(box.adjusted(3, 3, -3, -3), T("radius.sm"), T("radius.sm"))
                state = self.quality(field) if field else "missing"
                text = self._format(field) if field else self._text("blank")
                if state != "valid" and (i == 1 or state != "missing"):
                    text = self._text(state)
                    p.fillRect(box.adjusted(2, 2, -2, -2), ink("warning.subtle"))
                role = "instrument.actual" if i == 1 else "instrument.selected"
                scale = "title.lg" if h >= 36 and w >= 108 else "md"
                label(p, box.adjusted(4, 0, -4, 0), text, role if state == "valid" else "text.primary",
                      scale, weight="semibold")


class EngineCluster(ComparisonHost, IndexedSelection, PanelInstrument):
    """按发动机编号显示等量程转速弧及独立温压读数。限制区间由宿主提供。"""

    selection_changed = Signal(str, arguments=["engine_id"])
    _title = "A10"
    _fields = {"ids": "str[]", "n1": "pct[]", "egt": "celsius[]", "oil": "psi[]", "phase": "str"}
    _defaults = {"limits": {}, "columns": 2, "max_pct": 110}
    _limits = {"columns": (1, 16), "max_pct": (1, 10000)}
    _minimum = (224, 246)
    _column_width = 166

    def _validate_config(self, options):
        limits = options["limits"]
        if type(options["columns"]) is not int:
            raise ValueError("列数需要整数")
        if (not isinstance(limits, Mapping) or limits.keys() - {"n1", "egt", "oil"}
                or not all(interval(pair) for pair in limits.values())):
            raise ValueError("限制按通道提供下限和上限")

    def _summary(self):
        if self._selected is None:
            return super()._summary()
        return " · ".join([str(self._selected), self._format("phase"), *(
            self._name(k)+" "+self._cell(self._selected, k) for k in ("n1", "egt", "oil")
        )])

    def _reading(self, key, field):
        value, state = self._at(key, field)
        text = self._cell(key, field, digits=1 if field == "n1" else None)
        limits = self._config["limits"].get(field)
        if value is not None and limits and not limits[0] <= value <= limits[1]:
            text += " "+self._text("above" if value > limits[1] else "below")
        return text

    def _draw_column(self, p, box, key, chosen):
        w, h = box.width(), box.height()
        color = "instrument.actual" if chosen else "text.primary"
        label(p, QRectF(box.x(), box.y(), w, 25), key+" · "+self._format("phase"),
              color, "title.sm", weight="semibold")
        if chosen and self._expanded:
            for i, field in enumerate(("n1", "egt", "oil")):
                limits = self._config["limits"].get(field)
                span = f"{limits[0]:g} – {limits[1]:g}" if limits else self._text("blank")
                step = (h-26)/3
                row = QRectF(box.x(), box.y()+26+i*step, w, step/2)
                label(p, row, self._name(field)+" · "+span, "text.secondary", "sm")
                state = self._at(key, field)[1]
                label(p, row.translated(0, step/2), self._cell(key, field)+" · "+self._text(state),
                      color, weight="medium")
            return
        bottom = min(80, h*.32)
        face = box.adjusted(0, 24, 0, -bottom)
        r = max(4, min(w*.45, face.height()*.72))
        center = QPointF(face.center().x(), face.center().y()+r*.34)
        span = self._config["max_pct"]
        arc(p, center, r, -104, 208, "border.strong", 6)
        value, state = self._at(key, "n1")
        if value is not None and state == "valid":
            arc(p, center, r, -104, 208*min(1., max(0., value/span)), color, 6)
        ticks(p, center, r-6, -104, 208, 20, 5, length=min(10, r*.15))
        limits = self._config["limits"].get("n1")
        if limits:
            for bound in limits:
                if 0 <= bound <= span:
                    angle = -104+208*bound/span
                    p.setPen(pen("instrument.draft", 3))
                    p.drawLine(polar(center, r-8, angle), polar(center, r+5, angle))
        label(p, QRectF(box.x(), center.y()-r*.53, w, 18),
              self._name("n1"), "text.secondary", "sm")
        label(p, QRectF(box.x(), center.y()-10, w, 28), self._reading(key, "n1"),
              color, "title.lg" if r > 75 else "md", weight="semibold")
        for i, field in enumerate(("egt", "oil")):
            row = QRectF(box.x(), box.bottom()-bottom+i*bottom/2, w, bottom/2)
            p.setPen(pen("border"))
            p.drawLine(row.topLeft(), row.topRight())
            label(p, row.adjusted(0, 0, -w*.63, 0), self._name(field), "text.secondary", "sm",
                  align=Qt.AlignLeft)
            label(p, row.adjusted(w*.37, 0, 0, 0), self._reading(key, field), "text.primary",
                  "md", align=Qt.AlignRight, weight="medium")


class AngleOfAttack(DataInstrument):
    """迎角阶梯。构型与刻度绑定外部标定，比例与角度各自独立。"""

    _title = "A11"
    _fields = {"angle": "deg?", "ratio": "float?", "config_id": "str", "probe": "str"}
    _defaults = {"scale": "degrees", "bands": (), "calibration_id": ""}
    _choices = {"scale": ("degrees", "ratio")}
    _preferred = (510, 270)
    _minimum = (232, 186)

    def __init__(self, parent=None, *, clock=None):
        self._bound = ""
        self._hover = None
        super().__init__(parent, clock=clock)

    def set_config(self, **options) -> None:
        """变更刻度时请同时提供对应分段，未提供则撤下原标定。"""
        if options.get("scale", self._config["scale"]) != self._config["scale"]:
            options.setdefault("bands", ())
        super().set_config(**options)

    def _validate_config(self, candidate):
        check_bands(candidate["bands"])

    def _configured(self, previous):
        if any(previous[k] != self._config[k] for k in ("bands", "scale", "calibration_id")):
            self._bound = self._config["calibration_id"]
        self._changed(None)
        self._accessible()

    def _changed(self, previous):
        if not self._bound and self._config["bands"]:
            self._bound = self._value("config_id", trusted=True) or ""
        self._hover = None

    def _bands(self):
        return self._config["bands"] if self._bound and self._bound == self._value(
            "config_id", trusted=True) else ()

    def _field(self):
        return "angle" if self._config["scale"] == "degrees" else "ratio"

    def _summary(self):
        bands = self._bands()
        key = self._field()
        return " · ".join((self._describe(key), self._describe("config_id"), self._describe("probe"),
                           *(band_text(b, self._unit(key)) for b in bands))) + (
            "" if bands else " · "+self._text("uncalibrated"))

    def _layout(self):
        gap = T("layout.gutter")
        face, cells, wide = split(QRectF(self.rect()).adjusted(gap, gap, -gap, -gap), 3)
        return face.adjusted(0, 14, 0, -26), cells, wide

    def mouseMoveEvent(self, event):
        rect = self._layout()[0]
        bands = self._bands()
        self._hover = None
        if rect.contains(event.position()) and bands:
            lo, hi = bands[0]["low"], bands[-1]["high"]
            sample = lo+(rect.bottom()-event.position().y())/rect.height()*(hi-lo)
            self._hover = next((b for b in bands if b["low"] <= sample <= b["high"]), None)
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = None
        self.update()
        super().leaveEvent(event)

    def _draw(self, p, area):
        face, cells, wide = self._layout()
        key = self._field()
        value = self._value(key, trusted=True)
        bands = self._bands()
        readout(self, p, cells[0], key, wide=wide, role="instrument.actual")
        readout(self, p, cells[1], "config_id", wide=wide)
        readout(self, p, cells[2], "probe", wide=wide)
        if not bands or face.height() < 16:
            label(p, face, self._text("uncalibrated"), "text.secondary")
            return
        lo, hi = bands[0]["low"], bands[-1]["high"]
        left, width = face.left()+face.width()*.28, face.width()*.4
        def y(v):
            return face.bottom()-face.height()*min(1., max(0., (v-lo)/(hi-lo)))
        def width_at(v):
            return width*(.54+.46*min(1., max(0., (v-lo)/(hi-lo))))
        values = []
        for b in bands:
            a, z = b["low"], b["high"]
            values.extend((a, z))
            count = max(1, min(36, round((y(a)-y(z))/14)))
            for i in range(count):
                bottom = a+(z-a)*i/count
                top = a+(z-a)*(i+1)/count
                bar = QRectF(left, y(top), width_at(top), max(1, y(bottom)-y(top)-2))
                p.fillRect(bar, ink(b.get("role", "instrument.actual")))
            p.setPen(pen("text.primary", 1.5))
            p.drawLine(QPointF(left-5, y(a)), QPointF(left, y(a)))
        if wide or self.hasFocus():
            last = float("inf")
            for v in sorted(set(values)):
                if last-y(v) >= 17:
                    label(p, QRectF(face.x(), y(v)-10, left-face.x()-10, 20),
                          f"{v:g}"+self._unit(key), "text.secondary", "sm", align=Qt.AlignRight)
                    last = y(v)
        if value is not None:
            tip = QPointF(left+width_at(value)+5, y(value))
            marker(p, tip, 90, 0, 7)
            prefix = "↑ " if value > hi else "↓ " if value < lo else ""
            label(p, QRectF(tip.x()+16, tip.y()-13, face.right()-tip.x()-16, 26),
                  prefix+self._format(key), "instrument.actual", align=Qt.AlignLeft, weight="semibold")
        info = self._text("degrees" if key == "angle" else "normalized")
        if self._hover:
            info += " · "+band_text(self._hover, self._unit(key))
        elif self.hasFocus():
            info += " · "+" / ".join(f"{v:g}" for v in sorted(set(values)))
        label(p, QRectF(face.x(), face.bottom()+10, face.width(), 20), info, "text.secondary", "sm")


class RadioAltimeter(DataInstrument):
    """相对地表的高度。仅在量程、传感器和测高值都有效时绘制测距端点。"""

    _title = "A12"
    _fields = {"height": "ft", "sensor": "str", "in_range": "bool"}
    _defaults = {"range_ft": 2500, "show_ground": True}
    _limits = {"range_ft": (.01, 1.e7)}
    _minimum = (242, 196)
    _preferred = (536, 246)

    def _height(self):
        in_range = self._value("in_range", trusted=True)
        value = self._value("height", trusted=True)
        if in_range is False or (value is not None and not 0 <= value <= self._config["range_ft"]):
            return None, "out_of_range"
        for key in ("height", "sensor", "in_range"):
            if self.quality(key) != "valid":
                return None, self.quality(key)
        return (value, "valid") if self._value("sensor") else (None, "missing")

    def _range_text(self):
        return "0–"+f"{self._config['range_ft']:g} "+self._unit("height")

    def _summary(self):
        return " · ".join((super()._summary(), self._text("range")+" "+self._range_text(),
                           self._text(self._height()[1])))

    def _configured(self, previous):
        self._accessible()

    def _draw(self, p, area):
        gap = T("layout.gutter")
        face, cells, wide = split(area.adjusted(gap, gap, -gap, -gap), 3)
        value, state = self._height()
        status = self._format("height") if state == "valid" else self._text(state)
        if value is None and self.quality("height") != "valid":
            label(p, cells[0], status, "instrument.draft", weight="medium")
        else:
            readout(self, p, cells[0], "height", wide=wide, value=status,
                    role="instrument.actual" if value is not None else "instrument.draft")
        readout(self, p, cells[1], "sensor", wide=wide)
        row = cells[2]
        align = Qt.AlignLeft if wide else Qt.AlignCenter
        left = row.x()+T("layout.icon.gap")
        label(p, QRectF(left, row.center().y()-22, row.width()-10, 20), self._text("range"),
              "text.secondary", "sm", align=align)
        label(p, QRectF(left, row.center().y(), row.width()-10, 24), self._range_text(),
              scale="title.md" if wide else "sm", align=align, weight="medium")
        x, ground = face.x()+face.width()*.34, face.bottom()-face.height()*.16
        if self._config["show_ground"]:
            path = QPolygonF([QPointF(face.left(), face.bottom()), QPointF(face.right(), face.bottom())])
            outline = ((1, -.13), (.84, -.04), (.72, -.08), (.58, 0), (.34, 0), (.2, -.06), (0, .02))
            for dx, dy in outline if wide else ((1, 0), (0, 0)):
                path.append(QPointF(face.left()+dx*face.width(), ground+dy*face.height()))
            p.setPen(Qt.NoPen)
            p.setBrush(ink("instrument.ground"))
            p.drawPolygon(path)
        if value is None:
            label(p, face, status, "text.secondary", "title.md")
            return
        radius = min(face.width()*.25, face.height()*.38)
        span = max(1, ground-face.top()-radius*.56)
        y = ground-span*(value/self._config["range_ft"])**.5
        aircraft(p, QPointF(x, y), radius, side=True)
        anchor = x+face.width()*.17
        p.setPen(pen("instrument.grid"))
        for level in (y, ground):
            p.drawLine(QPointF(x, level), QPointF(anchor+10, level))
        if wide and ground-y > 44:
            for i in range(1, 8):
                top = y+(ground-y)*i/8
                p.drawLine(QPointF(x, top), QPointF(x+8, top))
        p.setPen(pen("instrument.actual", 2))
        p.drawLine(QPointF(anchor, y), QPointF(anchor, ground))
        if ground-y > 16:
            marker(p, QPointF(anchor, y), 180, 0, 4)
            marker(p, QPointF(anchor, ground), 0, 0, 4)
        else:
            p.drawEllipse(QPointF(anchor, ground), 2, 2)
        py = max(face.top()+14, min(ground-20, (y+ground)/2))
        label(p, QRectF(anchor+12, py-14, face.right()-anchor-12, 28), status,
              "instrument.actual", "title.sm", weight="semibold")


class AirDataVector(PanelInstrument):
    """独立读入空速和地速。风从标记点吹向箭头，只有共用基准才能旋转。"""

    _title = "A14"
    _fields = {"tas": "kt", "gs": "kt", "wind_from": "deg?", "wind_speed": "kt", "reference": "str", "heading": "deg"}
    _defaults = {"orientation": "north_up", "draw_aircraft": True}
    _choices = {"orientation": ("north_up", "heading_up")}
    _preferred = (570, 320)
    _minimum = (232, 196)

    def _bearing(self, field):
        reference = self._value("reference", trusted=True)
        angle = self._value(field, trusted=True)
        supplied = self._channels.readings[field].reference
        if angle is None or not reference or (supplied and supplied != reference):
            return None
        return angle % 360

    def _angles(self):
        heading = self._bearing("heading")
        source = self._bearing("wind_from")
        speed = self._value("wind_speed", trusted=True)
        if speed is None or speed <= 0:
            source = None
        origin = 0 if self._config["orientation"] == "north_up" else heading
        if origin is None or not self._value("reference", trusted=True):
            return None, None, None
        return (origin, (heading-origin)%360 if heading is not None else None,
                (source-origin)%360 if source is not None else None)

    def _direction(self):
        if self._value("wind_speed", trusted=True) == 0:
            return self._text("calm_wind")
        angle = self._bearing("wind_from")
        if angle is None:
            return self._text("blank")
        return f"{round(angle)%360:03d}" + self._unit("wind_from")+" "+self._value("reference")

    def _summary(self):
        orientation = "north_up" if self._config["orientation"] == "north_up" else "flight_up"
        return " · ".join((self._text(orientation), self._name("wind_from")+" "+self._direction(),
                           super()._summary()))

    def _configured(self, previous):
        self._accessible()

    def _draw(self, p, area):
        pad = T("layout.gutter")
        rect = area.adjusted(pad, pad, -pad, -pad)
        face, cells, wide = split(rect, 3)
        if not wide:
            for i, key in enumerate(("tas", "gs", "wind_from", "wind_speed")):
                h = rect.height()/4
                row = QRectF(rect.x(), rect.y()+h*i, rect.width(), h)
                label(p, row.adjusted(0, 0, -row.width()*.54, 0), self._name(key),
                      "text.secondary", align=Qt.AlignLeft)
                text = self._direction() if key == "wind_from" else self._format(key)
                if self.quality(key) != "valid" and key != "wind_from":
                    text = self._text(self.quality(key))
                label(p, row.adjusted(row.width()*.47, 0, 0, 0), text, "instrument.actual",
                      "title.sm", align=Qt.AlignRight, weight="medium")
            return
        readout(self, p, cells[0], "tas", role="instrument.actual")
        readout(self, p, cells[1], "gs")
        readout(self, p, cells[2], "wind_speed", caption=self._name("wind_from")+" "+self._direction(),
                role="instrument.actual")
        origin, heading, source = self._angles()
        if origin is None:
            label(p, face, self._text("reference")+" · "+self._text("missing"), "text.secondary")
            return
        center = face.center()
        r = min(face.width(), face.height())/2-7
        compass_ring(self, p, center, r, origin=origin)
        marker(p, center, 0, r-1, 5, role="text.primary")
        if heading is not None and self._config["draw_aircraft"]:
            aircraft(p, center, r*.25, heading)
            side = 30 if source is not None and abs(delta(source, heading))%180 < 20 else 0
            tag = disc(polar(center, r*.49, heading+side), 24)
        if source is not None:
            vector(p, center, r*.65, -r*.67, source, r)
            tail = polar(center, r*.65, source)
            p.setPen(pen("instrument.actual", 1.5))
            p.setBrush(ink("bg.base"))
            p.drawEllipse(tail, 4, 4)
        if heading is not None and self._config["draw_aircraft"]:
            p.fillRect(tag.adjusted(2, 14, -2, -14), ink("bg.muted"))
            label(p, tag, f"{round(heading+origin)%360:03}"+self._unit("heading"),
                  "text.primary", "sm", weight="medium")


class CourseDeviation(DataInstrument):
    """独立航道偏差表。针位只按当前导航源的单位与满偏量解释。"""

    _title = "A17"
    _fields = {"source": "str", "course": "deg", "deviation": "float", "full": "float", "unit": "str", "flag": "str"}
    _defaults = {"dots_each_side": 5, "show_flag": True}
    _limits = {"dots_each_side": (1, 16)}
    _minimum = (234, 160)
    _preferred = (552, 230)

    def __init__(self, parent=None, *, clock=None):
        self._hover = False
        super().__init__(parent, clock=clock)

    def _validate_config(self, candidate):
        if type(candidate["dots_each_side"]) is not int:
            raise ValueError("每侧点数须为整数")

    def _configured(self, previous):
        self._accessible()

    def deviation_fraction(self) -> float | None:
        """返回带符号的实际满偏比例，无法确定来源、量程或单位时返回 None。"""
        return _course_fraction(self)

    def _suffix(self):
        unit = self._value("unit")
        return self._text("unit.deg", "°") if unit in ("deg", "°") else " "+(unit or self._text("blank"))

    def _dot_text(self):
        if self.deviation_fraction() is None:
            return self._text("blank")
        dot = self._value("full")/self._config["dots_each_side"]
        return self._text("per_dot")+" "+f"{dot:g}"+self._suffix()

    def _summary(self):
        return super()._summary()+" · "+self._dot_text()

    def _geometry(self):
        center = QPointF(self.width()/2, self.height()*.47)
        half = center.x()-max(48, self.width()*.11)
        f = self.deviation_fraction()
        return center, half, None if f is None else center.x()+half*min(1, max(-1, f))

    def mouseMoveEvent(self, event):
        center, half, x = self._geometry()
        self._hover = x is not None and abs(x-event.position().x()) <= self._hit_size()/2
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def _draw(self, p, area):
        center, half, x = self._geometry()
        h = min(48, area.height()*.2)
        n = self._config["dots_each_side"]
        top = QRectF(14, 6, area.width()-28, 30)
        info = self._format("source")
        if self._config["show_flag"]:
            info += "  ·  "+self._format("flag")
        label(p, top.adjusted(0, 0, -top.width()*.4, 0), info, "instrument.actual",
              align=Qt.AlignLeft, weight="semibold")
        label(p, top.adjusted(top.width()*.6, 0, 0, 0), self._name("course")+" "+self._format("course"),
              align=Qt.AlignRight, weight="medium")
        y = center.y()
        for sign, key in ((-1, "left"), (1, "right")):
            left = center.x()+sign*half
            label(p, disc(QPointF(left+sign*28, y), 17), self._text(key), scale="sm")
            if x is not None:
                offset = -sign*38 if abs(x-left) < 34 else 0
                label(p, QRectF(left-40+offset, y+16, 80, 22), f"{sign*self._value('full'):+g}"+self._suffix(),
                      "text.secondary", "sm")
        p.setPen(pen("instrument.grid"))
        p.drawLine(center-QPointF(half+8, 0), center+QPointF(half+8, 0))
        p.setBrush(ink("bg.base"))
        p.setPen(pen("text.secondary", 1.5))
        for i in range(-n, n+1):
            r = min(3., half/n*.22) if i else min(13., half/n*.44)
            p.drawEllipse(disc(center+QPointF(i*half/n, 0), max(1, r)))
        if x is not None:
            p.setPen(pen("instrument.actual", 3.5))
            p.drawLine(QPointF(x, y-h), QPointF(x, y+h))
            if abs(self.deviation_fraction()) > 1:
                right = self.deviation_fraction() > 0
                marker(p, QPointF(x+(12 if right else -12), y), 270 if right else 90, 0, 5)
            text = f"{self._value('deviation'):+g}"+self._suffix()
            if self.hasFocus() or self._hover:
                text += "  ·  "+self._dot_text()
        else:
            text = next((self._text(self.quality(k)) for k in self._fields if self.quality(k) != "valid"),
                        self._text("invalid"))
        label(p, QRectF(4, area.height()-38, area.width()-8, 34), text,
              "instrument.actual" if x is not None else "text.primary", "title.sm", weight="semibold")


class ApproachDeviation(DataLayer):
    """主飞行显示的双轴偏差。独立检查两轴，点击继续由主显示处理。"""

    _title = "A18"
    _hosts = ("B02",)
    _fields = {"lat_source": "str", "vert_source": "str", "lat_dots": "float?", "vert_dots": "float?", "full_dots": "float"}
    _defaults = {"step_dots": .5, "positive": "right_up"}
    _limits = {"step_dots": (.001, 100)}
    _choices = {"positive": ("right_up", "right_down", "left_up", "left_down")}

    def __init__(self):
        super().__init__()
        self._axis = None

    def _deselect(self):
        self._axis = None

    def axis_fractions(self) -> tuple[float | None, float | None]:
        """返回向右、向上为正的两轴比例。不可用的轴返回 None，超限时不截断。"""
        full = self._value("full_dots")
        def one(key, sign):
            dots = self._value(key+"_dots")
            if not full or full < 0 or dots is None or not self._value(key+"_source"):
                return None
            return dots/full if sign in self._config["positive"] else -dots/full
        return one("lat", "right"), one("vert", "up")

    def _axis_text(self, i):
        axis = ("lat", "vert")[i]
        name = self._value(axis+"_source") or self._text("A18."+axis+"_source")
        f = self.axis_fractions()[i]
        if f is None:
            return name+" × "+self._text("invalid")
        direction = ("axis_up" if f > 0 else "axis_down") if i else ("right" if f > 0 else "left")
        return " ".join((name, f"{self._value(axis+'_dots'):+g}", self._text("dots"),
                         self._text(direction) if f else "")).strip()

    def _summary(self):
        axes = (0, 1) if self._axis is None else (self._axis,)
        return " · ".join(self._axis_text(i) for i in axes)

    def _input(self, event):
        if event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_PageUp, Qt.Key_PageDown):
                self._axis = int(event.key() == Qt.Key_PageDown)
            elif event.key() == Qt.Key_Escape and self._axis is not None:
                self._axis = None
            else:
                return False
            self._update()
            return True
        return False

    def _paint(self, p):
        host = self._host()
        if host._compact():
            row = QRectF(4, host.height()-32, host.width()-8, 30)
            p.fillRect(row, ink("bg.muted"))
            label(p, row, self._summary(), "instrument.selected", "sm")
            return
        box = host._guidance_area()
        bottom = QRectF(box.x(), box.bottom()-34, box.width()-44, 32)
        right = QRectF(box.right()-40, box.top()+26, 40, box.height()-62)
        for i, (track, f) in enumerate(zip((bottom, right), self.axis_fractions())):
            axis = ("lat", "vert")[i]
            name = self._value(axis+"_source") or self._text("blank")
            p.fillRect(track, ink("primary.subtle" if self._axis == i else "bg.muted"))
            title = (QRectF(track.x(), track.top(), track.width(), 24) if i else
                     QRectF(track.x()+2, track.top(), min(track.width()*.25, 54), track.height()))
            label(p, title, name, weight="semibold", scale="sm")
            span = (track.height() if i else track.width())/2-(30 if i else title.width()+6)
            center = track.center()
            if span < 8 or f is None:
                label(p, disc(center, 16), "×", "instrument.draft", "title.lg", weight="semibold")
                continue
            step = self._config["step_dots"]/self._value("full_dots")
            stride = step*max(1, 1+int(5/(span*step))) if step < 1 else step
            count = int(1/stride+1.e-10)
            def point(value):
                return center+(QPointF(0, -value*span) if i else QPointF(value*span, 0))
            p.setPen(pen("text.secondary", 1.4))
            p.setBrush(Qt.NoBrush)
            for j in range(-count, count+1):
                if j:
                    p.drawEllipse(disc(point(j*stride), 2 if j%2 else 3))
            offset = QPointF(10, 0) if i else QPointF(0, 10)
            p.drawLine(center-offset, center+offset)
            tip = point(max(-1, min(1, f)))
            role = "instrument.selected"
            marker(p, tip-QPointF(0, 6), 180, 0, 6, hollow=True, role=role)
            if abs(f) > 1:
                marker(p, point(1 if f > 0 else -1), (180 if f > 0 else 0) if i else
                       (270 if f > 0 else 90), -10, 4, role=role)
            if self._axis == i:
                note = QRectF(box.left()+2, box.top(), box.width()-4, 24)
                p.fillRect(note, ink("bg.base"))
                label(p, note, self._axis_text(i), role, weight="medium")


class DmeReadout(DataInstrument):
    """显示测距仪给出的斜距、接近率和保持来源，不从航线推算距离。"""

    _title = "A20"
    _fields = {"station": "str", "slant": "nm", "closing": "kt", "hold": "bool", "source": "str"}
    _defaults = {"distance_digits": 1, "show_closing": True}
    _limits = {"distance_digits": (0, 5)}
    _preferred = (548, 244)
    _minimum = (248, 176)

    def _validate_config(self, candidate):
        if type(candidate["distance_digits"]) is not int:
            raise ValueError("小数位应为整数")

    def _format(self, field):
        value = self._value(field)
        if value is None:
            return super()._format(field)
        if field == "hold":
            return self._text("dme_hold" if value else "dme_track")
        if field == "closing":
            return f"{value:+g} "+self._unit(field)
        if field == "slant":
            return (f"{value:.{self._config['distance_digits']}f} "+self._unit(field)
                    if value >= 0 else self._text("invalid"))
        return super()._format(field)

    def _link(self):
        value = self._value("slant", trusted=True)
        return bool(self._value("source", trusted=True) and self._value("station", trusted=True)
                    and value is not None and value >= 0)

    def _draw(self, p, area):
        gap = T("layout.gutter")
        count = 3 if self._config["show_closing"] else 2
        face, cells, wide = split(area.adjusted(gap, gap, -gap, -gap), count)
        readout(self, p, cells[0], "station", wide=wide, caption=self._name("station"))
        readout(self, p, cells[1], "slant", wide=wide, role="instrument.actual")
        if count == 3:
            readout(self, p, cells[2], "closing", wide=wide)
        status = self._format("source")+"  ·  "+self._format("hold")
        title = QRectF(face.x(), face.y(), face.width(), 30)
        p.fillRect(title, ink("primary.subtle"))
        label(p, title, status, "instrument.selected" if self._value("hold") else "text.primary",
              weight="semibold")
        face = face.adjusted(0, 38, 0, 0)
        if not wide:
            label(p, face, self._name("source")+"  "+self._format("source"), "text.secondary")
            return
        if not self._link():
            key = next((k for k in ("station", "source", "slant") if self.quality(k) != "valid"), None)
            label(p, face, self._text(self.quality(key) if key else "invalid"), "text.secondary")
            return
        origin = QPointF(face.left()+face.width()*.24, face.y()+face.height()*.24)
        end = QPointF(face.right()-face.width()*.16, face.bottom()-face.height()*.22)
        aircraft(p, origin, min(face.width()*.21, face.height()*.35), side=True)
        p.setPen(pen("instrument.ground", 3))
        p.drawLine(face.bottomLeft(), face.bottomRight())
        p.setPen(pen("instrument.grid", 1.5, True))
        p.drawLine(origin, QPointF(origin.x(), face.bottom()))
        p.setPen(pen("instrument.actual", 2, True))
        p.drawLine(origin, end)
        p.setPen(pen("text.secondary", 2))
        p.setBrush(ink("bg.muted"))
        p.drawPolygon(QPolygonF([end, QPointF(end.x()-11, face.bottom()), QPointF(end.x()+11, face.bottom())]))
        for radius in (10, 17):
            for start in (-125, 55):
                arc(p, end, radius, start, 70, "instrument.actual", 1.5)
        p.setBrush(ink("instrument.actual"))
        p.drawEllipse(end, 4, 4)
        label(p, QRectF(origin.x()+8, origin.y()-2, face.right()-origin.x()-10, 26),
              self._format("slant"), "instrument.actual", align=Qt.AlignRight, weight="medium")
        label(p, QRectF(origin.x()+8, end.y()+6, end.x()-origin.x()-32, 26),
              self._format("station"), align=Qt.AlignRight, weight="semibold")


class ApproachMinimums(DataLayer):
    """独立高度基准的最低标准标记。到达由宿主显式报告。"""

    minimum_state_changed = Signal(bool, arguments=["reached"])
    _title = "A21"
    _hosts = ("B02",)
    _fields = {"kind": "str", "minimum": "ft", "source": "str", "current": "ft", "reached": "bool"}
    _defaults = {"tick_ft": 100, "edge_marker": True}
    _limits = {"tick_ft": (1, 1.e6)}

    def __init__(self):
        super().__init__()
        self._reported = None

    def _basis(self):
        if not self._value("source") or self._value("kind") not in ("DA", "DH", "MDA"):
            return False
        refs = {self._channels.readings[k].reference for k in ("current", "minimum")}
        return len(refs-{""}) < 2 and self._value("minimum") is not None

    def minimum_state(self) -> bool | None:
        """读取当前来源明确报告的到达事件，失去基准或未报告时为 None。"""
        if not self._basis():
            return None
        origin = self._channels.readings["reached"].reference
        if origin and origin != self._value("source"):
            return None
        return self._value("reached")

    def _changed(self):
        current = self.minimum_state()
        context = self._value("source"), self._value("kind"), self._value("minimum"), current
        if self._reported != context:
            self._reported = context
            if current is not None:
                self.minimum_state_changed.emit(current)

    def _state_text(self):
        state = self.minimum_state()
        if state is None:
            return self._text("blank")
        return self._text("minimum_reached" if state else "minimum_pending")

    def _summary(self):
        if not self._basis():
            return self._text("A21")+" · "+self._text("invalid")
        return " · ".join((self._value("kind"), f"{self._value('minimum'):g} "+self._text("unit.ft"),
                           self._value("source"), self._state_text()))

    def _paint(self, p):
        host = self._host()
        role = "instrument.draft" if self.minimum_state() else "instrument.selected"
        if host._compact():
            rows = 1+int(any(v._title == "A18" and v.is_visible() for v in host.layers()))
            line = QRectF(4, host.height()-rows*32, host.width()-8, 30)
            p.fillRect(line, ink("bg.muted"))
            label(p, line, self._summary(), role, "sm")
            return
        slot = host._slots["attitude"]
        strip = QRectF(slot.right()-56, slot.y(), 56, slot.height())
        p.fillRect(strip, ink("bg.muted"))
        row = QRectF(strip.x(), strip.top(), strip.width(), 24)
        label(p, row, self._value("kind") or self._text("blank"), role, weight="semibold")
        label(p, row.translated(0, 24), self._value("source") or self._text("blank"), scale="sm")
        state = row.translated(0, strip.height()-24)
        if self.minimum_state():
            p.fillRect(state, ink("warning.subtle"))
        label(p, state, self._state_text(), "text.primary", "sm", weight="medium")
        if not self._basis():
            label(p, strip, "×", role, "title.lg")
            return
        minimum = self._value("minimum")
        label(p, row.translated(0, 48), f"{minimum:g} "+self._text("unit.ft"), role, "sm", weight="semibold")
        current = self._value("current")
        if current is None:
            label(p, strip, self._text(self.quality("current")), "text.secondary", "sm")
            return
        rail = strip.adjusted(0, 84, 0, -40)
        if rail.height() < 36:
            return
        x = strip.right()-9
        mid = rail.center().y()
        span = rail.height()/2
        step = max(24, rail.height()/6)
        shift = (current-minimum)/self._config["tick_ft"]*step
        p.setPen(pen("instrument.grid"))
        p.drawLine(QPointF(x, rail.top()), QPointF(x, rail.bottom()))
        for i in range(-3, 4):
            if abs(i*step) <= span:
                p.drawLine(QPointF(x-5, mid+i*step), QPointF(x, mid+i*step))
        label(p, QRectF(strip.x(), mid-11, strip.width()-16, 22), f"{current:g}", "text.primary", "sm")
        if abs(shift) > span and not self._config["edge_marker"]:
            return
        target = QPointF(x, mid+max(-span, min(span, shift)))
        marker(p, target-QPointF(0, 6), 180, 0, 6, hollow=True, role=role)
        if abs(shift) > span:
            marker(p, target, 0 if shift > 0 else 180, -12, 4, role=role)


class ComTuner(RadioTuner):
    """通信电台。仅按调用方给出的有序信道表预览，保持标识符字符串原貌。"""

    swap_requested = Signal(str, str, arguments=["radio", "standby"])
    _title = "A23"
    _fields = {"radio": "str", "active": "str", "standby": "str", "spacing": "khz", "activity": "str"}
    _device, _activity_field = "radio", "activity"
    _defaults = {"channel_plan": (), "show_swap": True, "read_only": False}

    def _validate_config(self, candidate):
        plan = candidate["channel_plan"]
        if (not isinstance(plan, tuple) or not all(isinstance(s, str) and s.strip() for s in plan)
                or len(set(plan)) != len(plan)):
            raise ValueError("请按顺序提供互不重复的非空信道字符串")

    def _context_fields(self):
        return "radio", "active", "standby", "spacing"

    def _available(self):
        plan = self._config["channel_plan"]
        return (bool(self._value("radio", trusted=True))
                and (self._value("spacing", trusted=True) or 0) > 0
                and all(self._value(field, trusted=True) in plan for field in ("active", "standby")))

    def _change(self, direction):
        plan = self._config["channel_plan"]
        start = self._draft if self._draft is not None else self._value("standby")
        self._stage(plan[(plan.index(start)+direction) % len(plan)])

    def _matches_applied(self, get):
        return (get("radio") == self._value("radio") and get("spacing") == self._value("spacing")
                and get("active") == self._draft and get("standby") in self._config["channel_plan"])

    def _send(self, value):
        self.swap_requested.emit(self._value("radio"), value)

    def _display(self, value):
        return value

    def _footer(self):
        return self._name("spacing")+"  "+self._format("spacing")


class NavTuner(RadioTuner):
    """导航接收机。步进以整数千赫累计，生效与台站识别是独立事件。"""

    tune_requested = Signal(str, float, arguments=["receiver", "frequency"])
    _title = "A24"
    _fields = {"receiver": "str", "active": "mhz", "standby": "mhz", "ident": "str?", "status": "str"}
    _device, _activity_field = "receiver", "status"
    _defaults = {"step_khz": 50, "decimals": 2, "read_only": False, "show_swap": True,
                 "range_mhz": ()}
    _limits = {"step_khz": (1, 1000000), "decimals": (0, 6)}

    def __init__(self, parent=None, *, clock=None):
        self._last_station = self._retired = None
        super().__init__(parent, clock=clock)

    def _validate_config(self, candidate):
        step, digits, limits = (candidate[k] for k in ("step_khz", "decimals", "range_mhz"))
        if (type(step) is not int or type(digits) is not int or step*10**digits%1000
                or not isinstance(limits, tuple) or limits and not interval(limits, positive=True)):
            raise ValueError("请设置足以显示步进的小数位和递增频率区间")

    def _context_fields(self):
        return "receiver", "active", "standby"

    def _available(self):
        bounds = self._config["range_mhz"]
        active = self._value("active", trusted=True)
        standby = self._value("standby", trusted=True)
        return (bool(self._value("receiver", trusted=True)) and active is not None and standby is not None
                and 0 < active < 1.e10 and 0 < standby < 1.e10
                and (not bounds or bounds[0] <= standby <= bounds[1]))

    def _change(self, direction):
        start = self._draft if self._draft is not None else self._value("standby")
        value = (round(start*1000)+self._config["step_khz"]*direction)/1000
        bounds = self._config["range_mhz"]
        if 0 < value < 1.e10 and (not bounds or bounds[0] <= value <= bounds[1]):
            self._stage(value)

    def _matches_applied(self, get):
        return (get("receiver") == self._value("receiver") and get("active") == self._draft
                and finite(get("standby")) and get("standby") > 0)

    def _send(self, value):
        self.tune_requested.emit(self._value("receiver"), value)

    def _changed(self, previous):
        anchor = self._value("receiver", trusted=True), self._value("active", trusted=True)
        ident = self._value("ident", trusted=True)
        if self._last_station is not None and anchor != self._last_station[:2]:
            self._retired = self._last_station[2]
        if ident != self._retired or self.data() is None:
            self._retired = None
        self._last_station = (*anchor, ident) if self.data() is not None else None
        super()._changed(previous)

    def station_ident(self) -> str | None:
        """仅在主频有效且收到新台标后返回识别码。换台保留的旧识别码会被抑制。"""
        ident = self._value("ident", trusted=True)
        if (not self._value("receiver", trusted=True) or not self._value("active", trusted=True)
                or self._value("status", trusted=True) != "IDENT" or ident == self._retired):
            return None
        return ident or None

    def _display(self, value):
        return f"{value:.{self._config['decimals']}f} "+self._unit("active")

    def _format(self, field):
        if field == "ident":
            return self.station_ident() or self._text("blank")
        if field in ("active", "standby") and self._value(field) is not None:
            return self._display(self._value(field))
        return super()._format(field)

    def _footer(self):
        return (self._name("ident")+"  "+self._format("ident")+"    ·    "+
                self._text("tune_step")+f"  {self._config['step_khz']} "+self._text("unit.kHz", "kHz"))


class TransponderPanel(IntentEditor, PanelInstrument):
    """四位八进制代码。选择、草稿与主机确认值各自保存，识别灯只读取反馈。"""

    code_requested = Signal(str, arguments=["code"])
    _title = "A26"
    _fields = {"code": "str", "mode": "str", "ident": "bool", "reported": "ft?"}
    _defaults = {"show_reported": True, "allow_preview": True, "read_only": False}
    _minimum = (246, 204)
    _preferred = (538, 238)

    def __init__(self, parent=None, *, clock=None):
        self._digit = 0
        super().__init__(parent, clock=clock)

    def _context_fields(self):
        return "mode", "code"

    def _matches_applied(self, get):
        return get("mode") == self._value("mode") and get("code") == self._draft

    def _available(self):
        return self._config["allow_preview"] and bool(self._value("mode", trusted=True)) and bool(self._code())

    def _code(self):
        text = self._value("code", trusted=True)
        return text if text and len(text) == 4 and all(c in "01234567" for c in text) else None

    def _format(self, field):
        if field == "code" and self._value(field) is not None and self._code() is None:
            return self._text("invalid")
        return super()._format(field)

    def _put(self, digit, *, advance=True):
        if not self._can_edit():
            return
        base = self._draft or self._code()
        self._stage(base[:self._digit]+str(digit)+base[self._digit+1:])
        if advance:
            self._digit = (self._digit+1)%4
        self._accessible()
        self.update()

    def _send(self, value):
        self.code_requested.emit(value)

    def _cells(self):
        gap = T("layout.inline.gap")
        wide = self.width() > 448 and self._config["show_reported"]
        w = (self.width()-(148 if wide else 0)-5*gap)/4
        h = min(84, self.height()-114-self._hit_size())
        return [QRectF(gap+(gap+w)*i, 58, w, h) for i in range(4)]

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._can_edit():
            for i, box in enumerate(self._cells()):
                if box.contains(event.position()):
                    self._digit = i
                    self._accessible()
                    self.update()
                    return
            for i, box in enumerate(self._keys()):
                if box.contains(event.position()):
                    self._put(i)
                    return
        super().mousePressEvent(event)

    def _summary(self):
        return super()._summary()+" · "+self._name("code")+f" {self._digit+1} / 4"

    def keyPressEvent(self, event):
        key = event.key()
        if self._can_edit() and key in (Qt.Key_Left, Qt.Key_Right):
            self._digit = (self._digit+(1 if key == Qt.Key_Right else -1))%4
            self._accessible()
            self.update()
        elif Qt.Key_0 <= key <= Qt.Key_9:
            if key <= Qt.Key_7:
                self._put(int(key)-int(Qt.Key_0))
        elif self._can_edit() and key in (Qt.Key_Up, Qt.Key_Down):
            digit = int((self._draft or self._code())[self._digit])
            self._put((digit+(1 if key == Qt.Key_Up else -1))%8, advance=False)
        else:
            super().keyPressEvent(event)

    def _keys(self):
        start = self._cells()[0].bottom()+4
        width = min(self._hit_size()+14, (self.width()-12)/8)
        return [QRectF(self.width()/2+(i-4)*width, start, width, self._hit_size()) for i in range(8)]

    def _draw(self, p, area):
        cells = self._cells()
        wide = self.width() > 448 and self._config["show_reported"]
        header = QRectF(10, 0, cells[-1].right()-10, 32)
        label(p, header.adjusted(0, 0, -header.width()*.5, 0), self._format("mode"), align=Qt.AlignLeft)
        label(p, header.adjusted(header.width()*.48, 0, 0, 0),
              self._name("ident")+"  "+self._format("ident"),
              "instrument.actual" if self._value("ident", trusted=True) else "text.secondary",
              align=Qt.AlignRight, weight="semibold")
        line = QRectF(8, 30, header.width(), 24)
        label(p, line, self._text("octal_digits")+" · "+self._text("confirmed_code")+" "+self._format("code"),
              "text.secondary", "sm", align=Qt.AlignLeft)
        digits = self._draft or self._code()
        for i, box in enumerate(cells):
            chosen = self._digit == i and self._can_edit()
            p.setPen(pen("focus" if chosen else "border", 2 if chosen else 1))
            p.setBrush(ink("primary.subtle" if chosen else "bg.muted"))
            p.drawRoundedRect(box, T("radius.md"), T("radius.md"))
            label(p, box, digits[i] if digits else self._text("blank"),
                  "instrument.draft" if self._draft else "text.primary", "display", weight="semibold")
        if self._config["show_reported"]:
            if wide:
                readout(self, p, QRectF(area.right()-142, 40, 138, 98), "reported")
            else:
                label(p, QRectF(6, area.bottom()-44, area.width()-12, 20),
                      self._name("reported")+" "+self._format("reported"), "text.secondary", "sm")
        for i, box in enumerate(self._keys()):
            label(p, box, str(i), "text.primary" if self._can_edit() else "text.secondary")
        label(p, QRectF(6, area.bottom()-24, area.width()-12, 24), self._status(), "instrument.draft", "sm")


class AutoflightSelector(IntentEditor, PanelInstrument):
    """四轴目标与实测并列。切换速度基准时使原有草稿和待确认失效。"""

    target_requested = Signal(str, float, arguments=["axis", "value"])
    _title = "A27"
    _fields = {"ias": "kt", "heading": "deg", "alt": "ft", "vs": "ft_min", "sel_ias": "kt?", "sel_mach": "float?", "sel_hdg": "deg", "sel_alt": "ft", "sel_vs": "ft_min"}
    _defaults = {"alt_step_ft": 100, "heading_step": 1, "vs_step": 100, "ias_step": 1,
                 "mach_step": .01, "speed_mode": "auto", "read_only": False}
    _limits = {"alt_step_ft": (1, 10000), "vs_step": (1, 10000), "heading_step": (.01, 180),
               "ias_step": (.01, 100), "mach_step": (.0001, 1)}
    _choices = {"speed_mode": ("auto", "ias", "mach")}
    _minimum = (292, 286)
    _preferred = (724, 306)
    _axes = ("ias", "heading", "alt", "vs")
    _steps = {"sel_ias": "ias_step", "sel_mach": "mach_step", "sel_hdg": "heading_step",
              "sel_alt": "alt_step_ft", "sel_vs": "vs_step"}

    def __init__(self, parent=None, *, clock=None):
        self._axis = 0
        super().__init__(parent, clock=clock)

    def _targets(self):
        mode = self._config["speed_mode"]
        mach = mode == "mach" or (mode == "auto" and self.quality("sel_ias") == "missing"
                                  and self._value("sel_mach", trusted=True) is not None)
        return ("sel_mach" if mach else "sel_ias", "sel_hdg", "sel_alt", "sel_vs")

    def selected_axis(self) -> str:
        """当前编辑轴，键名与整帧中的生效目标字段一致。"""
        return self._targets()[self._axis]

    def _context_fields(self):
        return ("sel_ias", "sel_mach") if self._axis == 0 else (self.selected_axis(),)

    def _available(self):
        value = self._value(self.selected_axis(), trusted=True)
        return value is not None and (self._axis != 0 or value >= 0)

    def _matches_applied(self, get):
        key = self.selected_axis()
        if key == "sel_mach" and self._config["speed_mode"] == "auto" and get("sel_ias") is not None:
            return False
        return get(key) == self._draft

    def _send(self, value):
        self.target_requested.emit(self.selected_axis(), value)

    def _select(self, index):
        if not self._pending and index != self._axis:
            self.cancel_edit()
            self._axis = index
            self._finish("idle")

    def _change(self, sign):
        if not self._can_edit():
            return
        key = self.selected_axis()
        start = self._draft if self._draft is not None else self._value(key)
        value = round(start+sign*self._config[self._steps[key]], 8)
        if key == "sel_hdg":
            value %= 360
        if self._axis == 0:
            value = max(0, value)
        self._stage(float(value))

    def _summary(self):
        return self._name(self.selected_axis())+" · "+super()._summary()

    def _boxes(self):
        gap = T("layout.inline.gap")
        cols = 2 if self.width() < 604 else 4
        rows = 4//cols
        w = (self.width()-gap*(cols+1))/cols
        h = (self.height()-36-gap*rows)/rows
        return [QRectF(gap+i%cols*(w+gap), gap+i//cols*(h+gap), w, h) for i in range(4)]

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._pending:
            for i, box in enumerate(self._boxes()):
                if box.contains(event.position()):
                    self._select(i)
                    if box.y()+box.height()*.25 <= event.position().y() <= box.bottom()-box.height()*.25:
                        self._change(1 if event.position().x() >= box.center().x() else -1)
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right):
            self._select((self._axis+(1 if key == Qt.Key_Right else -1))%4)
        elif key in (Qt.Key_Down, Qt.Key_Up):
            self._change(1 if key == Qt.Key_Up else -1)
        else:
            super().keyPressEvent(event)

    def _display(self, key, value):
        if value is None:
            return self._text(self.quality(key))
        if key in ("heading", "sel_hdg"):
            return f"{value%360:03g}"+self._unit(key)
        if key == "sel_mach":
            return f"{value:.4f}".rstrip("0").rstrip(".")
        return (f"{value:+g}" if key in ("vs", "sel_vs") else f"{value:g}")+" "+self._unit(key)

    def _draw(self, p, area):
        for i, (box, active, measured) in enumerate(zip(self._boxes(), self._targets(), self._axes)):
            focused = self._axis == i
            p.setPen(pen("focus" if focused else "border", 1.5 if focused else 1))
            p.setBrush(ink("bg.muted" if focused else "bg.base"))
            p.drawRoundedRect(box, T("radius.md"), T("radius.md"))
            head = min(42, box.height()*.22)
            row = QRectF(box.left()+4, box.top()+2, box.width()-8, head)
            title = self._text("mach") if active == "sel_mach" else self._name(measured)
            label(p, row, title, weight="semibold")
            height = (box.height()-head-6)/3
            compact = height < 45
            for n, (text, role) in enumerate((("active_target", "instrument.selected"),
                                             ("target_editing", "instrument.draft"),
                                             ("measured", "text.primary"))):
                cell = QRectF(row.x(), row.bottom()+height*n, row.width(), height)
                key = measured if n == 2 else active
                value = self._draft if n == 1 else self._value(key, trusted=True)
                output = self._display(key, value)
                if n == 1:
                    if value is None or not focused:
                        output = self._text("blank")
                    if focused and self._can_edit():
                        output = "‹  "+output+"  ›"
                if compact:
                    label(p, cell.adjusted(0, 0, -cell.width()*.61, 0), self._text(text),
                          "text.secondary", "xs", align=Qt.AlignLeft)
                    label(p, cell.adjusted(cell.width()*.39, 0, 0, 0), output, role,
                          "xs", weight="medium", align=Qt.AlignRight)
                else:
                    label(p, cell.adjusted(0, 0, 0, -height*.6), self._text(text), "text.secondary", "sm")
                    label(p, cell.adjusted(0, height*.36, 0, 0), output, role, "title.sm", weight="medium")
        label(p, QRectF(4, area.bottom()-34, area.width()-8, 32), self._status(), "instrument.draft")


class FlightLegProgress(DataInstrument):
    """当前航段与预计到达。跨日差按到达读数的采集日和显示时区计算。"""

    details_changed = Signal(bool, arguments=["expanded"])
    _title = "A29"
    _fields = {"start": "str", "end": "str", "track": "deg", "remaining": "nm", "total": "nm", "eta": "datetime", "reference": "str"}
    _defaults = {"time_zone": "UTC", "show_progress": True}
    _preferred = (628, 246)
    _minimum = (260, 186)

    def __init__(self, parent=None, *, clock=None):
        self._expanded = False
        super().__init__(parent, clock=clock)

    def _validate_config(self, candidate):
        _zone(candidate["time_zone"])

    def _configured(self, previous):
        self._accessible()

    def _progress(self):
        remaining, total = (self._value(k, trusted=True) for k in ("remaining", "total"))
        if (not total or remaining is None or not 0 <= remaining <= total
                or not all(self._value(k, trusted=True) for k in ("start", "end"))):
            return None
        return 1-remaining/total

    def _arrival(self, expanded):
        when = self._value("eta")
        if when is None:
            return self._text(self.quality("eta"))
        zone = _zone(self._config["time_zone"])
        arrival = when.astimezone(zone)
        sampled = self._channels.readings["eta"].sampled_at or self.data().meta.sampled_at
        stamp = arrival.strftime("%Y-%m-%d %H:%M:%S %Z" if expanded else "%H:%M %Z")
        if sampled is not None:
            days = (arrival.date()-sampled.astimezone(zone).date()).days
            if days:
                stamp += f"  {days:+d} "+self._text("day_offset")
        return stamp

    def _format(self, field):
        if field == "eta":
            return self._arrival(self._expanded)
        if field == "track" and self._value("track") is not None:
            ref = self._value("reference", trusted=True)
            own = self._channels.readings["track"].reference
            if ref and (not own or own == ref):
                return f"{round(self._value('track'))%360:03}"+self._unit(field)+" "+ref
            return self._text("invalid")
        return super()._format(field)

    def _toggle(self):
        self._expanded = not self._expanded
        self._accessible()
        self.update()
        self.details_changed.emit(self._expanded)

    def keyPressEvent(self, event):
        if (event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat()
                or event.key() == Qt.Key_Escape and self._expanded):
            self._toggle()
        else:
            super().keyPressEvent(event)

    def _endpoint(self):
        return QRectF(self.width()*.66, 0, self.width()*.34, max(52, self.height()*.44))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._endpoint().contains(event.position()):
            self._toggle()
            return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        pad = T("layout.inset.pad_x")
        rect = area.adjusted(pad, 0, -pad, 0)
        wide = self.width() >= 440
        line = QRectF(rect.x(), 4, rect.width(), 36)
        for key, align in (("start", Qt.AlignLeft), ("end", Qt.AlignRight)):
            top = line.adjusted(0, 0, -line.width()*.65, 0) if key == "start" else line.adjusted(
                line.width()*.65, 0, 0, 0)
            label(p, top, self._format(key), "instrument.selected" if key == "end" else "text.primary",
                  "title.sm", weight="semibold", align=align)
        progress = self._progress()
        if progress is not None and self._config["show_progress"]:
            label(p, line, f"{progress:.0%}", "instrument.actual", weight="medium")
            if wide:
                a, b = QPointF(rect.x()+18, rect.height()*.33), QPointF(rect.right()-18, rect.height()*.33)
                mid = a+(b-a)*progress
                p.setPen(pen("instrument.grid", 2, dashed=True))
                p.drawLine(a, b)
                p.setPen(pen("instrument.actual", 3))
                p.drawLine(a, mid)
                p.setBrush(ink("bg.base"))
                p.drawEllipse(a, 6, 6)
                marker(p, b-QPointF(0, 7), 180, 0, 7, hollow=True)
                aircraft(p, mid, 16, 90)
        h = rect.height()
        top = h*.48 if wide else 42
        count = 3 if wide else 2
        width = rect.width()/count
        for i, field in enumerate(("track", "remaining", "eta")[:count]):
            cell = QRectF(rect.x()+i*width, top, width, min(76, (h-top)*.58))
            readout(self, p, cell, field, wide=False, role="instrument.actual" if i == 1 else "text.primary",
                    value=self._arrival(False) if field == "eta" else None)
        stamp = self._arrival(True)
        if not self._expanded and not wide:
            stamp = self._name("eta")+"  "+self._arrival(False)
        elif not self._expanded and self._value("eta"):
            stamp = self._value("eta").astimezone(_zone(self._config["time_zone"])).strftime("%Y-%m-%d")
        label(p, QRectF(rect.x(), h-44, rect.width(), 38), stamp,
              "instrument.selected" if self._expanded else "text.secondary", weight="medium")


class FlightTrim(AxisSelection, DataInstrument):
    """三轴配平。中立点数组固定按俯仰、横滚、偏航排序，与视觉顺序无关。"""

    selection_changed = Signal(str, arguments=["axis"])
    _title = "A30"
    _fields = {"pitch": "pct", "roll": "pct", "yaw": "pct", "neutral": "pct[]"}
    _axes = ("pitch", "roll", "yaw")
    _defaults = {"axis_order": _axes, "span": 100}
    _limits = {"span": (.001, 1.e6)}
    _preferred = (624, 250)
    _minimum = (250, 202)

    def _validate_config(self, candidate):
        order = candidate["axis_order"]
        if not isinstance(order, tuple) or len(order) != 3 or not all(k in order for k in self._axes):
            raise ValueError("轴顺序必须恰好包含俯仰、横滚和偏航")

    def _neutral(self, key):
        values = sequence(self._value("neutral", trusted=True))
        i = self._axes.index(key)
        return member(values[i], "pct", self._now(), trusted=True)[0] if i < len(values) else None

    def _ends(self, key):
        lo, hi = ("pitch_down", "pitch_up") if key == "pitch" else ("left", "right")
        return self._text(key+"_low", self._text(lo)), self._text(key+"_high", self._text(hi))

    def _info(self):
        key = self._selected
        low, high = self._ends(key)
        neutral = self._neutral(key)
        text = self._text("blank") if neutral is None else f"{neutral:g}"+self._unit(key)
        return (low+" / "+high+f"   ±{self._config['span']:g}"+self._unit(key)
                +"   ·   "+self._name("neutral")+" "+text)

    def _summary(self):
        return " · ".join((self._describe(self._selected), self._info(), super()._summary()))

    def _draw(self, p, area):
        span = self._config["span"]
        for key, box in self._rows().items():
            selected = key == self._selected
            wide = box.width() > 440
            if selected:
                p.fillRect(box, ink("primary.subtle"))
            y = box.center().y()
            left = box.left()+(114 if wide else 56)
            right = box.right()-(132 if wide else 68)
            center, half = (left+right)/2, (right-left)/2
            def x(value):
                return center+max(-1, min(1, value/span))*half
            role = "instrument.actual" if selected else "text.primary"
            label(p, QRectF(box.x()+6, y-16, 48, 32), self._name(key), role,
                  "md" if wide else "sm", align=Qt.AlignLeft, weight="semibold")
            if wide:
                low, high = self._ends(key)
                label(p, QRectF(left-54, y-16, 50, 32), low, "text.secondary", "sm")
                label(p, QRectF(right+4, y-16, 50, 32), high, "text.secondary", "sm")
            p.setPen(pen("instrument.grid", 2))
            p.drawLine(QPointF(left, y), QPointF(right, y))
            p.setPen(pen("text.secondary"))
            for j in range(-10, 11, 1 if wide else 5):
                at = center+half*j/10
                p.drawLine(QPointF(at, y+2), QPointF(at, y+(11 if j%5 == 0 else 6)))
            neutral = self._neutral(key)
            if neutral is not None and abs(neutral) <= span:
                p.setPen(pen("instrument.draft", 3 if selected else 2))
                p.drawLine(QPointF(x(neutral), y-9), QPointF(x(neutral), y+12))
            value = self._value(key, trusted=True)
            if value is not None:
                marker(p, QPointF(x(value), y-2), 0, 0, 7)
                prefix = "‹" if value < -span else "›" if value > span else ""
                text = prefix+f"{value:+g}"+self._unit(key)
            else:
                text = self._text(self.quality(key))
            label(p, QRectF(box.right()-68, y-16, 62, 32), text, role, "title.sm" if wide else "sm",
                  align=Qt.AlignRight, weight="semibold")
        label(p, QRectF(4, self.height()-34, self.width()-8, 32), self._info(), "text.secondary", "sm")


class TurbineSpeed(IndexedSelection, DataInstrument):
    """多转子百分比转速，按转子标识独立匹配参考转速和限制。"""

    details_changed = Signal(str, bool, arguments=["rotor", "expanded"])
    _title = "A31"
    _fields = {"engine": "str", "rotors": "str[]", "speeds": "pct[]", "limits": "pct[]", "refs": "rpm[]"}
    _defaults = {"max_pct": 110, "decimals": 1}
    _limits = {"max_pct": (.01, 1.e5), "decimals": (0, 5)}
    _id_column = "rotors"
    _column_width = 182
    _minimum = (238, 210)
    _preferred = (558, 276)

    def _validate_config(self, options):
        if type(options["decimals"]) is not int:
            raise ValueError("转速小数位须为整数")

    def _changed(self, previous):
        if previous is not None and self._value("engine") != getattr(self, "_engine", None):
            self._selected = None
            self._expanded = False
        self._engine = self._value("engine")
        super()._changed(previous)

    def _selection_changed(self, key):
        self._expanded = True
        self._accessible()
        self.details_changed.emit(key, True)

    def _expand(self, value):
        if self._expanded != value and self._selected:
            super()._expand(value)
            self.details_changed.emit(self._selected, value)

    def _summary(self):
        key = self._selected
        if not key:
            return super()._summary()
        return " · ".join((self._describe("engine"), key, *(self._name(k)+" "+self._cell(key, k)
                            for k in ("speeds", "limits", "refs"))))

    def _boxes(self):
        if self.width() >= 400 or not self._index:
            return super()._boxes()
        gap = T("layout.inline.gap")
        keys = tuple(self._index)
        n = min(len(keys), max(1, (self.height()-2*gap)//88))
        if n < len(keys):
            n = max(1, (self.height()-self._hit_size()-2*gap)//88)
        start = min(len(keys)-n, keys.index(self._selected)//n*n)
        height = (self.height()-gap-(self._hit_size() if len(keys)>n else 0))/n
        return {key: QRectF(gap, i*height+gap, self.width()-2*gap, height-gap)
                for i, key in enumerate(keys[start:start+n])}

    def mouseMoveEvent(self, event):
        for key, rect in self._boxes().items():
            if rect.contains(event.position()):
                self.set_selected_id(key)
                self._expand(True)
                break
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._selected:
            if self._boxes()[self._selected].contains(event.position()):
                self._expand(not self._expanded)
                return
        super().mousePressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._expand(True)

    def _draw_column(self, p, box, key, chosen):
        role = "instrument.actual" if chosen else "text.primary"
        value, state = self._at(key, "speeds")
        if state != "valid" or not self._value("engine", trusted=True):
            value = None
        limit, valid = self._at(key, "limits")
        if valid != "valid":
            limit = None
        speed = self._cell(key, "speeds", digits=self._config["decimals"])
        maximum = self._config["max_pct"]
        prefix = "↑ " if value is not None and value > maximum else ""
        title = self._format("engine")+" · "+key
        detail = self._name("limits")+" "+self._cell(key, "limits")
        if chosen and self._expanded:
            detail += "  /  "+self._cell(key, "refs")
        top = QRectF(box.x(), box.y(), box.width(), 24)
        if box.height() < 142 or self.width() < 400:
            label(p, top.adjusted(0, 0, -top.width()*.58, 0), title, align=Qt.AlignLeft)
            label(p, top.adjusted(top.width()*.42, 0, 0, 0), prefix+speed, role, align=Qt.AlignRight)
            rail(p, QRectF(box.x()+4, box.center().y()-3, box.width()-8, 6),
                 value, 0, maximum, limit=limit, role=role, filled=True)
        else:
            label(p, top, title, weight="semibold")
            r = min(box.width()*.44, (box.height()-58)*.74)
            center = QPointF(box.center().x(), box.y()+34+r)
            gauge(p, center, r, value, 0, maximum, limit=limit, role=role)
            label(p, QRectF(box.x(), center.y()-r*.42, box.width(), r*.54),
                  prefix+speed, role, "title.lg" if r < 82 else "display", weight="semibold")
        label(p, QRectF(box.x(), box.bottom()-24, box.width(), 24), detail, "instrument.draft", "sm")


class TurbineTemperature(DataInstrument):
    """温度表。阶段和测点对应的限制由同帧数据提供，可逐测点指定量程。"""

    _title = "A32"
    _fields = {"engine": "str", "probe": "str", "temperature": "celsius", "phase": "str", "limit": "celsius?"}
    _defaults = {"max_c": 1000, "step_c": 100, "probe_ranges": {}}
    _limits = {"max_c": (1, 1.e6), "step_c": (.01, 1.e6)}
    _preferred = (534, 288)
    _minimum = (256, 196)

    def _validate_config(self, candidate):
        probes = candidate["probe_ranges"]
        if not isinstance(probes, Mapping):
            raise ValueError("测点配置需为映射")
        for pair in ((candidate["max_c"], candidate["step_c"]), *probes.values()):
            if (not isinstance(pair, tuple) or len(pair) != 2 or not all(finite(x) for x in pair)
                    or not .01 <= pair[1] <= pair[0] <= 1.e6 or pair[0]/pair[1] > 180):
                raise ValueError("请提供温度上限和正步长，每圈最多 180 个主刻度")

    def _range(self):
        probe = self._value("probe", trusted=True)
        return self._config["probe_ranges"].get(probe, (self._config["max_c"], self._config["step_c"]))

    def _limit(self):
        if not all(self._value(key, trusted=True) for key in ("engine", "probe", "phase")):
            return None
        return self._value("limit", trusted=True)

    def _summary(self):
        return super()._summary()+" · "+self._text("range")+f" 0–{self._range()[0]:g} "+self._unit("temperature")

    def _configured(self, previous):
        self._accessible()

    def _draw(self, p, area):
        pad = T("layout.gutter")
        face, cells, wide = split(area.adjusted(pad, pad, -pad, -pad), 3)
        maximum, step = self._range()
        engine = self._format("engine")+" · "+self._format("probe")
        value = self._value("temperature", trusted=True)
        if not self._value("engine", trusted=True) or not self._value("probe", trusted=True):
            value = None
        limit = self._limit()
        prefix = "↑ " if value is not None and value > maximum else "↓ " if value is not None and value < 0 else ""
        readout(self, p, cells[0], "temperature", caption=engine, role="instrument.actual",
                value=prefix+self._format("temperature"), wide=wide)
        readout(self, p, cells[1], "phase", wide=wide)
        readout(self, p, cells[2], "limit", value=self._text("blank") if limit is None else None,
                role="instrument.draft", wide=wide)
        count = max(1, int(maximum/step+1.e-8))
        if not wide:
            bar = QRectF(face.x()+14, face.center().y()-4, face.width()-28, 8)
            rail(p, bar, value, 0, maximum, limit=limit)
            label(p, face.adjusted(0, 0, 0, -face.height()*.65), engine, weight="medium")
            label(p, face.adjusted(0, face.height()*.62, 0, 0), f"0 – {maximum:g} "+self._unit("temperature"),
                  "text.secondary", "sm")
            return
        center = face.center()
        r = min(face.width(), face.height())/2-7
        gauge(p, center, r, value, 0, maximum, limit=limit, start=-126, sweep=252, count=count*2,
              major=2, needle=True, zone=True, tick_fraction=count*step/maximum)
        stride = max(1, round(count/5))
        for i in range(0, count+1, stride):
            angle = -126+252*i*step/maximum
            point = polar(center, r*.68, angle)
            label(p, disc(point, 24), f"{i*step:g}", "text.secondary", "sm")
        text = self._format("temperature") if value is not None else self._text("blank")
        stamp = QRectF(center.x()-r*.45, center.y()+r*.16, r*.9, r*.28)
        p.fillRect(stamp, ink("bg.muted"))
        label(p, stamp, prefix+text, "instrument.actual", "title.md", weight="semibold")
        label(p, stamp.translated(0, r*.33), self._format("probe"), weight="medium")


class EngineOil(AxisSelection, PanelInstrument):
    """同台发动机的独立压力和温度。单位切换仅影响压力显示。"""

    pressure_unit_changed = Signal(str, arguments=["unit"])
    _title = "A36"
    _fields = {"engine": "str", "pressure": "psi", "temperature": "celsius"}
    _defaults = {"pressure_unit": "psi", "oil_bands": {}, "pressure_range": (0, 100),
                 "temperature_range": (0, 150)}
    _choices = {"pressure_unit": ("psi", "kPa")}
    _axes = ("pressure", "temperature")
    _header = 30
    _preferred = (590, 236)
    _minimum = (246, 222)

    def _validate_config(self, candidate):
        bands = candidate["oil_bands"]
        if not isinstance(bands, Mapping) or bands.keys()-set(self._axes):
            raise ValueError("工作区间须按通道给出")
        for field in self._axes:
            limits = candidate[field+"_range"]
            band = bands.get(field)
            if not interval(limits) or (band is not None and (not interval(band)
                    or band[0] < limits[0] or band[1] > limits[1])):
                raise ValueError("量程须递增且包含工作区间")

    def _configured(self, previous):
        self._accessible()

    def _selected_changed(self, key):
        self.update()

    def _unit(self, field):
        if field == "pressure":
            unit = self._config["pressure_unit"]
            return self._text("unit."+unit, unit)
        return super()._unit(field)

    def _number(self, field, n):
        if field == "pressure" and self._config["pressure_unit"] == "kPa":
            return f"{n*(.45359237*9.80665/.0254**2/1000):.1f}"
        return f"{n:g}"

    def _format(self, field):
        n = self._value(field)
        if field not in self._axes or n is None:
            return super()._format(field)
        text = self._number(field, n)+" "+self._unit(field)
        limits = self._config["oil_bands"].get(field)
        if limits and not limits[0] <= n <= limits[1]:
            text += " "+self._text("above" if n > limits[1] else "below")
        return text

    def _working(self):
        key = self._selected
        band = self._config["oil_bands"].get(key)
        if not band:
            return self._text("uncalibrated")
        return (self._name(key)+" · "+self._text("work_interval")+" "+
                "–".join(self._number(key, v) for v in band)+" "+self._unit(key))

    def _summary(self):
        return super()._summary()+" · "+self._working()

    def _toggle(self):
        unit = "psi" if self._config["pressure_unit"] == "kPa" else "kPa"
        self.set_config(pressure_unit=unit)
        self.pressure_unit_changed.emit(unit)

    def _unit_box(self):
        box = self._rows()["pressure"]
        return QRectF(box.right()-136, box.y(), 136, box.height() if box.width() >= 456 else 32)

    def mousePressEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton and self._unit_box().contains(event.position()):
            self._select("pressure")
            self._toggle()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if not self._details and event.key() == Qt.Key_Space:
            if not event.isAutoRepeat():
                self._toggle()
            return
        super().keyPressEvent(event)

    def _draw(self, p, area):
        label(p, QRectF(12, 2, area.width()-24, 30), self._name("engine")+" "+self._format("engine"),
              align=Qt.AlignLeft, weight="semibold")
        for field, row in self._rows().items():
            if field == self._selected:
                p.fillRect(row, ink("primary.subtle"))
            wide = row.width() >= 456
            top = row if wide else row.adjusted(0, 0, 0, 30-row.height())
            label(p, top.adjusted(8, 0, -top.width()+72, 0), self._name(field), align=Qt.AlignLeft)
            role = "instrument.actual" if self.quality(field) == "valid" else "text.primary"
            text = self._format(field) if self.quality(field) == "valid" else self._text(self.quality(field))
            label(p, top.adjusted(top.width()-142, 0, -8, 0), text, role, "md", align=Qt.AlignRight,
                  weight="semibold")
            left, right = (72, 152) if wide else (16, 16)
            bar = QRectF(row.left()+left, row.center().y()+(-8 if wide else 5), row.width()-left-right, 6)
            a, b = self._config[field+"_range"]
            band = self._config["oil_bands"].get(field)
            zones = (dict(low=band[0], high=band[1], role="success"),) if band else ()
            rail(p, bar, self._value(field, trusted=True), a, b, bands=zones)
            values = (a, *band, b) if band else (a, b)
            last = -1.e6
            for n in values:
                x = bar.left()+(n-a)/(b-a)*bar.width()
                if x-last >= 48:
                    label(p, QRectF(x-24, bar.bottom()+4, 48, 20), self._number(field, n),
                          "text.secondary", "sm")
                    last = x
        label(p, QRectF(4, area.bottom()-32, area.width()-8, 32), self._working(), "text.secondary", "sm")


class FuelConsumption(RecordRows, DataInstrument):
    """不在组件内积分。每台的流量和累计值都由外部计量提供。"""

    selection_changed = Signal(str, arguments=["engine_id"])
    _title = "A37"
    _fields = {"ids": "str[]", "flow": "float[]", "used": "float[]", "unit": "str", "elapsed": "s", "density_kg_l": "float?"}
    _defaults = {"flow_max": 1200, "show_total": True, "display_unit": "source"}
    _limits = {"flow_max": (.0001, 1e10)}
    _choices = {"display_unit": ("source", "kg", "L")}
    _record_key = ""
    _preferred = (624, 268)
    _foot_height = 62

    def __init__(self, parent=None, *, clock=None):
        self._all = True
        super().__init__(parent, clock=clock)

    def _changed(self, previous):
        current = self._selected
        super()._changed(previous)
        if current is not None and current not in self._index:
            self._all = True

    def set_selected_id(self, key) -> None:
        """选择发动机。传入空字符串返回全机汇总，不改变输入读数。"""
        self._check_thread()
        if key == "":
            if not self._all:
                self._all = True
                self._expanded = False
                self._accessible()
                self.update()
                self.selection_changed.emit("")
            return
        if key not in self._index:
            raise KeyError(key)
        before = self._all and self._selected == key
        self._all = False
        super().set_selected_id(key)
        if before:
            self._accessible()
            self.update()
            self.selection_changed.emit(key)

    def selected_id(self):
        """返回已选发动机编号，全机汇总时返回空字符串。"""
        return "" if self._all else self._selected

    def _step(self, delta):
        if self._all and self._index:
            self.set_selected_id(tuple(self._index)[0 if delta > 0 else -1])
        else:
            super()._step(delta)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.set_selected_id("")
            return
        super().keyPressEvent(event)

    def _units(self):
        incoming = self._value("unit", trusted=True)
        source = {"kg": "kg", "kg/h": "kg", "L": "L", "l": "L", "L/h": "L"}.get(incoming)
        unit = self._config["display_unit"]
        return source, source if unit == "source" else unit

    def _reading(self, key, field):
        value, status = self._at(key, field)
        if status != "valid" or value is None:
            return None, status
        source, unit = self._units()
        if not source or value < 0:
            return None, "invalid"
        raw = sequence(self._value(field))[self._index[key]]
        declared = getattr(raw, "unit", "") or self._channels.readings[field].unit
        expected = source+("/h" if field == "flow" else "")
        if declared and declared.lower().replace("_", "/") != expected.lower():
            return None, "invalid"
        if source != unit:
            density = self._value("density_kg_l", trusted=True)
            if density is None or density <= 0:
                return None, "density_required"
            value = value/density if source == "kg" else value*density
            if not finite(value):
                return None, "invalid"
        return value, status

    def _amount(self, key, field):
        value, state = self._reading(key, field)
        return self._with_unit(value, field) if value is not None else self._text(state)

    def _with_unit(self, value, field):
        unit = self._units()[1]
        suffix = self._text("unit."+unit, unit)
        if field == "flow":
            suffix += "/"+self._text("unit_hour")
        return f"{value:.7g} "+suffix

    def _sum(self, field):
        if not self._index or len(self._index) != len(sequence(self._value("ids"))):
            return self._text("incomplete")
        values = [self._reading(key, field)[0] for key in self._index]
        return self._text("incomplete") if None in values else self._with_unit(sum(values), field)

    def _heading(self):
        return self._name("flow")+"   /   "+self._name("used")

    def _totals(self):
        if self._all:
            return "   ·   ".join((self._text("total"), self._sum("flow"), self._sum("used")))
        return "   ·   ".join((self._selected, self._amount(self._selected, "flow"),
                              self._amount(self._selected, "used")))

    def _summary(self):
        return self._totals()+" · "+self._describe("elapsed")

    def _draw_row(self, p, row, key, selected):
        role = "instrument.actual" if not self._all and selected else "text.primary"
        w = row.width()
        h = row.height() if w >= 460 else row.height()/2
        line = QRectF(row.x(), row.y(), w, h)
        label(p, line.adjusted(0, 0, -w*.82, 0), key, role, align=Qt.AlignLeft, weight="semibold")
        value, _ = self._reading(key, "flow")
        right = 240 if w >= 460 else 114
        bar = QRectF(row.x()+w*.19, line.center().y()-5, w*.81-right, 10)
        rail(p, bar, value, 0, self._config["flow_max"], role="instrument.actual", filled=True)
        label(p, QRectF(bar.right()+2, line.y(), 110, h), self._amount(key, "flow"), role,
              align=Qt.AlignRight, weight="medium")
        used = (line.adjusted(w-118, 0, 0, 0) if w >= 460 else line.translated(0, h))
        label(p, used, (self._name("used")+"  " if w < 460 else "")+self._amount(key, "used"),
              role, align=Qt.AlignRight, weight="medium")

    def _draw_footer(self, p, box):
        line = box.adjusted(0, 0, 0, -box.height()/2)
        if self._config["show_total"] or not self._all:
            label(p, line, self._totals(), weight="semibold")
        label(p, line.translated(0, line.height()), self._name("elapsed")+" "+self._format("elapsed"),
              "text.secondary", "sm")


class AircraftFuelSystem(IndexedSelection, PanelInstrument):
    """油箱、泵与交输阀拓扑。泵通电和交输开关不参与流动反馈判定。"""

    selection_changed = Signal(str, arguments=["node_id"])
    _title = "A38"
    _fields = {"ids": "str[]", "fuel": "kg[]", "usable": "kg[]", "pumps": "bool[]", "crossfeed": "str", "flow": "bool[]"}
    _defaults = {"tank_capacity": (), "layout": "twin"}
    _choices = {"layout": ("twin", "list")}
    _preferred = (640, 312)
    _minimum = (264, 238)

    def _validate_config(self, options):
        caps = options["tank_capacity"]
        values = caps.values() if isinstance(caps, Mapping) else caps
        if (not isinstance(caps, (tuple, Mapping)) or
                not all(finite(v) and v > 0 for v in values)):
            raise ValueError("请按油箱编号或输入顺序提供正容量")

    def _measured(self, key, field):
        value, state = self._at(key, field)
        if state != "valid" or field in ("fuel", "usable") and value < 0:
            return None
        return value

    def _level(self, key):
        capacities = self._config["tank_capacity"]
        i = self._index[key]
        cap = (capacities.get(key) if isinstance(capacities, Mapping)
               else capacities[i] if i < len(capacities) else None)
        fuel = self._measured(key, "fuel")
        return fuel/cap if cap and fuel is not None else None

    def _total(self):
        values = [self._measured(key, "fuel") for key in self._index]
        if not values or None in values or len(values) != len(sequence(self._value("ids"))):
            return self._text("incomplete")
        return f"{sum(values):g} "+self._text("unit.kg", "kg")

    def _summary(self):
        if not self._selected:
            return super()._summary()
        return " · ".join((self._selected, *(self._name(f)+" "+self._cell(self._selected, f)
                          for f in ("fuel", "usable", "pumps", "flow")),
                          self._describe("crossfeed"), self._text("total")+" "+self._total()))

    def _twin(self):
        return (self._config["layout"] == "twin" and self.width() >= 492
                and self.height() >= 246 and len(self._index) == 2)

    def _boxes(self):
        keys = tuple(self._index)
        if not keys:
            return {}
        gap = T("layout.gutter")
        if self._twin():
            w = self.width()*.37
            return {key: QRectF(gap if i == 0 else self.width()-gap-w, gap, w, self.height()*.34)
                    for i, key in enumerate(keys)}
        count = max(1, min(len(keys), int((self.height()-72)/72)))
        h = (self.height()-76)/count
        start = min(len(keys)-count, keys.index(self._selected)//count*count)
        return {key: QRectF(gap, 6+i*h, self.width()-gap*2, h-4)
                for i, key in enumerate(keys[start:start+count])}

    def _draw(self, p, area):
        boxes = self._boxes()
        if not boxes:
            return super()._draw(p, area)
        twin = self._twin()
        y = area.height()*.62
        if twin:
            a, b = (box.center().x() for box in boxes.values())
            connection(p, QPointF(a, y), QPointF(b, y), False)
            state = self._value("crossfeed", trusted=True)
            valve(p, QPointF(area.center().x(), y), {"OPEN": True, "CLOSED": False}.get(state))
            label(p, QRectF(a+20, y-40, b-a-40, 24), self._name("crossfeed"), "text.secondary", "sm")
            label(p, QRectF(a+20, y+14, b-a-40, 24), self._format("crossfeed"), weight="medium")
        for key, box in boxes.items():
            chosen = key == self._selected
            role = "instrument.actual" if chosen else "text.primary"
            p.setPen(pen(role if chosen else "border", 1.5))
            p.setBrush(ink("primary.subtle" if chosen else "bg.muted"))
            p.drawRoundedRect(box, T("radius.md"), T("radius.md"))
            tank(p, QRectF(box.x()+8, box.y()+8, 16, box.height()-16), self._level(key))
            top = QRectF(box.left()+32, box.top()+4, box.width()-38, (box.height()-8)/(2 if twin else 3))
            label(p, top, key+" · "+self._cell(key, "fuel"), role, "title.sm" if twin else "sm",
                  weight="semibold", align=Qt.AlignLeft)
            label(p, top.translated(0, top.height()), self._name("usable")+" "+self._cell(key, "usable"),
                  "text.primary", "sm", align=Qt.AlignLeft)
            pump, active = (self._measured(key, f) for f in ("pumps", "flow"))
            if not twin:
                status = " · ".join(self._name(f)+" "+self._cell(key, f) for f in ("pumps", "flow"))
                label(p, top.translated(0, 2*top.height()), status, "text.secondary", "sm", align=Qt.AlignLeft)
                continue
            x = box.center().x()
            end = area.bottom()-72
            connection(p, QPointF(x, box.bottom()), QPointF(x, end), active, chosen)
            center = QPointF(x, (box.bottom()+y)/2)
            p.setPen(pen("instrument.actual" if pump else "instrument.grid", 2, dashed=pump is None))
            p.setBrush(ink("bg.base"))
            p.drawEllipse(disc(center, 13))
            label(p, disc(center, 13), self._text("pump_symbol") if pump is not None else "?", "text.primary", "sm")
            label(p, QRectF(x+18, center.y()-12, 68, 24), self._cell(key, "pumps"), "text.secondary", "sm",
                  align=Qt.AlignLeft)
            label(p, QRectF(box.x(), end+4, box.width(), 28), self._text("engine")+" "+key, weight="medium")
        extra = "" if twin else self._name("crossfeed")+" "+self._format("crossfeed")+"  ·  "
        label(p, QRectF(4, area.bottom()-(38 if twin else 66), area.width()-8, 32),
              extra+self._text("total")+" "+self._total(), weight="medium")
        if not twin:
            footer = self._selected+" · "+self._name("usable")+" "+self._cell(self._selected, "usable")
            if len(boxes) < len(self._index):
                footer = "‹    "+footer+"    ›"
            label(p, QRectF(4, area.bottom()-34, area.width()-8, 30), footer, "text.secondary", "sm")


class HighLiftDevices(AxisSelection, DataInstrument):
    """前后缘四个翼面。位置反馈、运动状态与手柄值分别显示。"""

    selection_changed = Signal(str, arguments=["surface"])
    _title = "A39"
    _fields = {"handle": "str", "flaps": "deg[]", "slats": "deg[]", "moving": "bool[]"}
    _axes = ("slats.left", "slats.right", "flaps.left", "flaps.right")
    _defaults = {"sides": ("L", "R"), "unit": "deg"}
    _choices = {"unit": ("deg", "pct")}
    _minimum = (268, 218)
    _preferred = (608, 316)

    def _validate_config(self, candidate):
        sides = candidate["sides"]
        if (not isinstance(sides, tuple) or len(sides) != 2 or not all(isinstance(v, str) and v for v in sides)
                or sides[0] == sides[1]):
            raise ValueError("需要两个不同的左右翼面标识")

    def _configured(self, previous):
        if self._config["unit"] != previous["unit"]:
            self._channels.fields = dict(self._channels.fields) | {
                field: self._config["unit"]+"[]" for field in ("flaps", "slats")
            }
            self._publish(None)
        self._accessible()

    def _item(self, field, i):
        kind = "bool" if field == "moving" else self._config["unit"]
        items = sequence(self._value(field, trusted=True))
        if i >= len(items):
            return None, self.quality(field) if self.quality(field) != "valid" else "missing"
        return member(items[i], kind, self._now(), trusted=True)

    def _surface(self, name):
        field, side = name.split(".")
        i = int(side == "right")
        value, status = self._item(field, i)
        moving, state = self._item("moving", i+(2 if field == "slats" else 0))
        unit = self._text("unit.deg", "°") if self._config["unit"] == "deg" else self._text("unit.%", "%")
        text = self._text(status) if value is None else f"{value:g}"+unit
        action = self._text(state) if moving is None else self._text("moving" if moving else "stationary")
        return self._config["sides"][i], text, action

    def _summary(self):
        return " · ".join((self._describe("handle"), self._name(self._selected.split(".")[0]),
                           *self._surface(self._selected)))

    def _layout(self):
        gap = T("layout.gutter")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        wide = area.width() > 440
        return (area.adjusted(0, 0, -min(216, area.width()*.38), 0) if wide else
                area.adjusted(0, 34, 0, -32)), wide

    def _rows(self):
        area, wide = self._layout()
        w, h = area.width()/2, area.height()/2
        return {k: QRectF(area.x()+i%2*w, area.y()+i//2*h, w, h) for i, k in enumerate(self._axes)}

    def _draw(self, p, area):
        face, wide = self._layout()
        center = face.center()
        r = min(face.width(), face.height())*.44
        if wide:
            aircraft(p, center, r, role="instrument.grid")
        for name, rect in self._rows().items():
            field, side = name.split(".")
            sign = -1 if side == "left" else 1
            fore = field == "slats"
            selected = name == self._selected
            role = "instrument.actual" if selected else "text.primary"
            side_text, text, action = self._surface(name)
            if not wide:
                if selected:
                    p.fillRect(rect, ink("primary.subtle"))
                top = QRectF(rect.x(), rect.y(), rect.width(), rect.height()*.5)
                label(p, top, self._name(field)+" · "+side_text, "text.secondary", "sm")
                label(p, top.translated(0, top.height()), text+"  "+action, role, "sm", weight="semibold")
                continue
            start = center+QPointF(sign*r*.19, r*(-.14 if fore else .22))
            end = center+QPointF(sign*r*.82, r*(.18 if fore else .35))
            angle = self._item(field, int(sign > 0))[0]
            active = self._item("moving", int(sign > 0)+(2 if fore else 0))[0]
            offset = 0 if angle is None else min(.18, max(-.18, angle/(560 if self._config["unit"] == "pct" else 220)))
            shift = QPointF(0, r*offset*(-1 if fore else 1))
            p.setPen(pen("instrument.outline", 7))
            p.drawLine(start+shift, end+shift)
            p.setPen(pen("instrument.selected" if fore else "instrument.actual", 4,
                         dashed=active is True, opacity=.35 if angle is None else 1))
            p.drawLine(start+shift, end+shift)
            x = center.x()+sign*face.width()*.38
            y = center.y()+r*(-.51 if fore else .7)
            line = QRectF(x-38, y-14, 76, 28)
            if selected:
                p.fillRect(line, ink("primary.subtle"))
            label(p, line, side_text+"  "+text, role, "sm", weight="semibold")
        handle = self._name("handle")+"  "+self._format("handle")
        if wide:
            x, y = face.right()+14, face.top()
            w = area.right()-x-10
            label(p, QRectF(x, y, w, 34), handle, "text.primary", "title.sm", weight="semibold")
            step = (face.height()-38)/2
            for i, field in enumerate(("slats", "flaps")):
                top = QRectF(x, y+38+i*step, w, step*.32)
                label(p, top, self._name(field), "text.secondary", "sm")
                for j, key in enumerate(self._axes[2*i:2*i+2]):
                    row = top.translated(0, top.height()*(j+1))
                    label(p, row, "   ".join(self._surface(key)),
                          "instrument.actual" if key == self._selected else "text.primary",
                          "sm", weight="medium")
        else:
            label(p, QRectF(4, 4, area.width()-8, 38), handle, weight="semibold")
            label(p, QRectF(4, area.bottom()-38, area.width()-8, 34),
                  "   ".join(self._surface(self._selected)), "instrument.actual")


class LandingGear(IndexedSelection, DataInstrument):
    """起落架支柱、锁定和舱门反馈。手柄状态不参与锁定判断。"""

    selection_changed = Signal(str, arguments=["gear_id"])
    _title = "A40"
    _fields = {"gear": "str[]", "locks": "str[]", "doors": "str[]", "handle": "str"}
    _defaults = {"layout": "tricycle", "show_doors": True, "positions": ("N", "L", "R")}
    _choices = {"layout": ("tricycle", "list")}
    _id_column = "gear"
    _preferred = (644, 300)
    _minimum = (262, 218)

    def _validate_config(self, candidate):
        ids = candidate["positions"]
        if (not isinstance(ids, tuple) or len(ids) != 3 or not all(isinstance(v, str) and v for v in ids)
                or len(set(ids)) != 3):
            raise ValueError("请依次提供前、左、右三个支柱编号")

    def _state(self, key, field):
        value, quality = self._at(key, field)
        if quality != "valid":
            return self._text(quality)
        names = {"UP": "gear_up", "DOWN": "gear_down", "CONFLICT": "gear_conflict",
                 "TRANSIT": "gear_transition"} if field == "locks" else {
            "SHUT": "door_shut", "CLOSED": "door_shut", "OPEN": "door_open",
            "TRANSIT": "gear_transition", "CONFLICT": "gear_conflict"}
        title = names.get(value)
        return self._text(title) if title else self._text("unknown")+" "+(value or "")

    def _summary(self):
        if not self._selected:
            return super()._summary()
        key = self._selected
        return " · ".join((key, self._describe("handle"), self._name("locks")+" "+self._state(key, "locks"),
                           self._name("doors")+" "+self._state(key, "doors")))

    def _face(self):
        if (self._config["layout"] == "tricycle" and self.width() >= 528
                and set(self._config["positions"]) == set(self._index)):
            return QRectF(6, 6, self.width()*.46, self.height()-12)
        return QRectF()

    def _nodes(self):
        face = self._face()
        if face.isEmpty():
            return {}
        r = min(face.width(), face.height())*.46
        return {key: QRectF(face.center().x()+x*r-34, face.center().y()+y*r-22, 68, 44)
                for key, (x, y) in zip(self._config["positions"], ((0, -.59), (-.72, .23), (.72, .23)))}

    def _boxes(self):
        if not self._index:
            return {}
        gap = T("layout.inline.gap")
        left = self._face().right()+gap
        available = self.height()-74
        count = min(len(self._index), max(1, int(available/self._hit_size())))
        if count < len(self._index):
            count = max(1, count-1)
            available -= self._hit_size()
        keys = tuple(self._index)
        start = min(len(keys)-count, keys.index(self._selected)//count*count)
        step = available/count
        return {k: QRectF(left, 66+i*step, self.width()-left-gap, step)
                for i, k in enumerate(keys[start:start+count])}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for key, rect in self._nodes().items():
                if rect.contains(event.position()):
                    self.set_selected_id(key)
                    return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        boxes = self._boxes()
        if not boxes:
            return super()._draw(p, area)
        face = self._face()
        if not face.isEmpty():
            aircraft(p, face.center(), min(face.width(), face.height())*.46, role="instrument.grid")
        for key, rect in self._nodes().items():
            lock, quality = self._at(key, "locks")
            if quality != "valid":
                lock = None
            role = "instrument.actual" if lock in ("DOWN", "UP") else "instrument.draft"
            p.setPen(pen(role, 2))
            p.setBrush(ink("primary.subtle" if key == self._selected else "bg.base"))
            p.drawRoundedRect(rect, T("radius.md"), T("radius.md"))
            spot = QPointF(rect.right()-17, rect.center().y())
            if lock in ("DOWN", "UP"):
                marker(p, spot+QPointF(0, 4 if lock == "DOWN" else -4),
                       0 if lock == "DOWN" else 180, 0, 7, role=role)
            else:
                symbol = "↔" if lock == "TRANSIT" else "×" if lock == "CONFLICT" else "?"
                label(p, disc(spot, 12), self._text("gear_symbol."+str(lock), symbol), role, "title.sm")
            label(p, rect.adjusted(2, 0, -28, 0), key, role, weight="semibold")
        first = next(iter(boxes.values()))
        head = QRectF(first.x(), 4, first.width(), 32)
        label(p, head, self._name("handle")+"  "+self._format("handle"), weight="semibold")
        fields = ("gear", "locks", "doors") if self._config["show_doors"] else ("gear", "locks")
        ratios = (.22, .44, .34) if len(fields) == 3 else (.3, .7)
        for key, row in [(None, head.translated(0, 32)), *boxes.items()]:
            x = row.left()
            selected = key == self._selected
            if selected:
                p.fillRect(row, ink("primary.subtle"))
            p.setPen(pen("border"))
            p.drawLine(row.bottomLeft(), row.bottomRight())
            for field, ratio in zip(fields, ratios):
                text = self._name(field) if key is None else key if field == "gear" else self._state(key, field)
                label(p, QRectF(x, row.y(), ratio*row.width(), row.height()), text,
                      "text.secondary" if key is None else "text.primary", "sm" if row.width() < 300 else "md",
                      weight="semibold" if selected else "regular")
                x += ratio*row.width()
        if len(boxes) < len(self._index):
            pos = tuple(self._index).index(self._selected)+1
            label(p, QRectF(0, self.height()-self._hit_size(), self.width(), self._hit_size()),
                  f"‹   {pos} / {len(self._index)}   ›", "text.secondary")


class FlightControlSurfaces(AirframeOverview, PanelInstrument):
    """按机体通道查看操纵面角度和指令。不可用通道禁止用指令代替实测。"""

    selection_changed = Signal(str, arguments=["surface"])
    _title = "A41"
    _fields = {"ids": "str[]", "ordered": "deg[]", "actual": "deg[]", "available": "bool[]"}
    _defaults = {"layout": "fixed_wing", "positive": "trailing_down", "positions": {}}
    _choices = {"layout": ("fixed_wing",), "positive": ("trailing_down", "trailing_up")}
    _columns = ("ids", "ordered", "actual")
    _segments = {
        "AIL L": ((-.96, .278, -.53, .2),), "AIL R": ((.96, .278, .53, .2),),
        "ELEV": ((-.34, .99, -.12, .94), (.34, .99, .12, .94)),
        "SPL": ((-.40, .04, -.24, .01), (.40, .04, .24, .01)),
        "SPL L": ((-.40, .04, -.24, .01),), "SPL R": ((.40, .04, .24, .01),),
    }

    def _feedback(self, key):
        enabled, status = self._at(key, "available")
        if status != "valid" or not enabled:
            return None, "invalid" if status == "valid" else status
        return self._at(key, "actual")

    def _deflection(self, key):
        value, state = self._feedback(key)
        if state != "valid":
            return 0.
        sign = 1 if self._config["positive"] == "trailing_down" else -1
        return sign*max(-.055, min(.055, value*.004))

    def _style(self, key):
        ok = self._feedback(key)[1] == "valid"
        return ("instrument.actual" if self._selected == key else "text.primary") if ok else "warning", not ok

    def _readout(self, key, column):
        if column == 0:
            return key, self._style(key)[0]
        field = self._columns[column]
        value, quality = self._feedback(key) if column == 2 else self._at(key, field)
        if quality != "valid":
            return self._text(quality), "text.secondary"
        return f"{value:+g}"+self._text("unit.deg", "°"), (
            "instrument.selected" if column == 1 else self._style(key)[0])

    def _sources(self, key):
        return " · ".join(self._name(k)+" "+origin(self, k, self._index[key]) for k in self._columns[1:])

    def _summary(self):
        if self._selected is None:
            return super()._summary()
        key = self._selected
        return " · ".join([*(self._name(k)+" "+self._readout(key, i)[0] for i, k in enumerate(self._columns)),
                           self._text(self._config["positive"]), self._sources(key)])

    def _draw_footer(self, p, box):
        show = self._expanded and self._selected is not None
        label(p, box, self._sources(self._selected) if show else self._text(self._config["positive"]),
              "text.secondary", "sm")


class CabinPressure(PanelInstrument):
    """座舱高度、座舱升降率和相对外界压差分别接入与失效。"""

    _title = "A42"
    _fields = {"cabin_alt": "ft", "cabin_rate": "ft_min", "differential": "psi"}
    _defaults = {"psi_scale": (-1, 10), "show_rate_arrow": True}
    _minimum = (208, 176)
    _preferred = (582, 250)

    def _validate_config(self, options):
        if not interval(options["psi_scale"]):
            raise ValueError("压差范围需要递增的端点")

    def _direction(self):
        rate = self._value("cabin_rate", trusted=True)
        return self._text("up" if rate > 0 else "down") if rate else ""

    def _describe(self, field):
        desc = super()._describe(field)
        if field == "cabin_rate" and self._direction():
            desc += " "+self._direction()
        return desc

    def _format(self, field):
        value = self._value(field)
        if field == "cabin_rate" and value is not None:
            return f"{value:+g} "+self._unit(field)
        return super()._format(field)

    def _draw(self, p, area):
        gap = T("layout.inset.pad_x")
        rect = area.adjusted(gap, gap, -gap, -gap)
        if rect.width() < 404 or rect.height() < 160:
            for i, key in enumerate(self._fields):
                h = rect.height()/3
                row = QRectF(rect.x(), rect.y()+h*i, rect.width(), h)
                label(p, row.adjusted(0, 0, -row.width()*.58, 0), self._name(key),
                      "text.secondary", "sm", align=Qt.AlignLeft)
                state = self.quality(key)
                text = self._format(key) if state == "valid" else self._text(state)
                label(p, row.adjusted(row.width()*.42, 0, 0, 0), text,
                      "instrument.actual" if i == 0 else "text.primary", weight="medium", align=Qt.AlignRight)
            return
        width = rect.width()*.56
        x, y, h = rect.x(), rect.y(), rect.height()
        label(p, QRectF(x, y, width, 26), self._name("cabin_alt"), "text.secondary",
              align=Qt.AlignLeft, weight="medium")
        cabin = QRectF(x, y+34, width-30, h-74)
        r = min(cabin.width()*.25, cabin.height()*.46)
        p.setPen(pen("border.strong", 2))
        p.setBrush(ink("bg.muted"))
        p.drawRoundedRect(cabin, r, r)
        for i in range(8):
            px = cabin.x()+(.22+.08*i)*cabin.width()
            p.fillRect(QRectF(px-3, cabin.top()+cabin.height()*.15, 6, 9), ink("border.strong"))
        line = cabin.center().y()+cabin.height()*.28
        p.setPen(pen("border.strong"))
        p.drawLine(QPointF(cabin.x()+r*.66, line), QPointF(cabin.right()-r*.66, line))
        state = self.quality("cabin_alt")
        value = self._format("cabin_alt") if state == "valid" else self._text(state)
        label(p, cabin.translated(0, 3), value, "instrument.actual", "display", weight="semibold")
        rate = self._value("cabin_rate", trusted=True)
        if rate and self._config["show_rate_arrow"]:
            angle = 0 if rate > 0 else 180
            length = cabin.height()*.35
            vector(p, QPointF(cabin.right()+15, cabin.center().y()), -length, length, angle, 100)
        row = QRectF(x, rect.bottom()-32, width, 30)
        label(p, row.adjusted(0, 0, -width*.58, 0), self._name("cabin_rate"), "text.secondary",
              "sm", align=Qt.AlignLeft)
        text = self._format("cabin_rate") if rate is not None else self._text(self.quality("cabin_rate"))
        label(p, row.adjusted(width*.42, 0, 0, 0), text, "text.primary", "title.sm",
              align=Qt.AlignRight, weight="medium")
        side = rect.adjusted(width+gap, 0, 0, 0)
        readout(self, p, QRectF(side.x(), side.y(), side.width(), h*.5), "differential")
        bar = QRectF(side.left()+10, y+h*.62, side.width()-20, 6)
        lo, hi = self._config["psi_scale"]
        value = self._value("differential", trusted=True)
        rail(p, bar, value, lo, hi)
        if value is not None:
            x0 = bar.x()+bar.width()*max(0., min(1., -lo/(hi-lo)))
            xv = bar.x()+bar.width()*max(0., min(1., (value-lo)/(hi-lo)))
            p.fillRect(QRectF(min(x0, xv), bar.y(), abs(xv-x0), bar.height()), ink("instrument.actual"))
        marks = [lo, hi]
        if lo < 0 < hi:
            marks.append(0)
        mid = (max(0, lo)+hi)/2 if hi > 0 else (lo+hi)/2
        if all(abs(mid-t)*bar.width()/(hi-lo) >= 40 for t in marks):
            marks.append(mid)
        for v in marks:
            xx = bar.x()+(v-lo)/(hi-lo)*bar.width()
            p.setPen(pen("text.secondary", 2 if v == 0 else 1))
            p.drawLine(QPointF(xx, bar.bottom()), QPointF(xx, bar.bottom()+8))
            offset = 28 if v == 0 and min(xx-bar.x(), bar.right()-xx) < 36 and lo < 0 < hi else 10
            label(p, QRectF(xx-22, bar.bottom()+offset, 44, 20), f"{v:g}", "text.secondary", "sm")


class AircraftHydraulics(RecordRows, PanelInstrument):
    """只读机载液压回路。开泵、阀位、压力和储液量来自独立输入。"""

    selection_changed = Signal(str, arguments=["circuit"])
    _title = "A43"
    _fields = {"circuits": "str[]", "pressure": "psi[]", "fluid": "pct[]", "pump": "str[]", "valve": "str[]"}
    _defaults = {"scale_psi": 3500, "show_isolation": True}
    _limits = {"scale_psi": (.01, 1e8)}
    _record_key = ""
    _id_column = "circuits"
    _row_height = 74
    _foot_height = 38
    _compact_width = 0
    _minimum = (256, 218)
    _preferred = (640, 288)

    def _boxes(self):
        if self.width() < 454 and len(self._index) == 2:
            gap = T("layout.inline.gap")
            h = (self.height()-self._head_height-self._foot_height)/2
            return {key: QRectF(gap, self._head_height+i*h, self.width()-gap*2, h)
                    for i, key in enumerate(self._ordered())}
        return super()._boxes()

    def _status(self, key, field):
        value, state = self._at(key, field)
        return self._text(state) if state != "valid" else self._cell(key, field)

    def _path(self, key):
        position, state = self._at(key, "valve")
        return {"OPEN": True, "CLOSED": False}.get(position.upper()) if state == "valid" else None

    def _sources(self, key):
        return " · ".join(self._name(k)+" "+origin(self, k, self._index[key])
                          for k in ("pump", "valve", "pressure"))

    def _summary(self):
        key = self._selected
        if key is None:
            return super()._summary()
        return " · ".join([key, *(self._name(k)+" "+self._status(key, k)
                                   for k in ("fluid", "pump", "valve", "pressure")), self._sources(key)])

    def _draw_row(self, p, row, key, selected):
        x, y, w, h = row.getRect()
        cy = row.center().y()
        role = "instrument.actual" if selected else "text.primary"
        isolation = self._config["show_isolation"]
        compact = w < 416
        label(p, QRectF(x, y, w*.16, h/2 if compact else h), key, role, "title.md", weight="semibold")
        pressure = self._status(key, "pressure")
        if compact:
            info = " · ".join(self._status(key, k) for k in ("fluid", "pump", "valve")
                              if isolation or k != "valve")
            label(p, QRectF(x, cy, w, h/2), info, "text.secondary")
            label(p, QRectF(x+w*.16, y, w*.84, h/2), pressure, role, "title.sm", align=Qt.AlignRight)
            return
        source = QPointF(x+w*.32, cy)
        end = QPointF(x+w*.77, cy)
        valve_state = self._path(key)
        connection(p, source, end, None if valve_state is None else False, selected)
        fluid, state = self._at(key, "fluid")
        tank(p, QRectF(x+w*.15, cy-20, 18, 40), fluid/100 if state == "valid" else None, role)
        label(p, QRectF(x+w*.15+20, cy-18, w*.17-20, 36), self._status(key, "fluid"), role, "sm")
        pump = QPointF(x+w*(.47 if isolation else .55), cy)
        radius = min(w*.073, h*.35)
        p.setBrush(ink("bg.base"))
        p.setPen(pen(role, 2))
        p.drawEllipse(disc(pump, radius))
        label(p, disc(pump, radius-2), self._status(key, "pump"), role, "sm", weight="medium")
        if isolation:
            center = QPointF(x+w*.65, cy)
            valve(p, center, valve_state, 11)
            label(p, QRectF(center.x()-.1*w, cy+14, .2*w, 18), self._status(key, "valve"),
                  "text.secondary", "sm")
        box = QRectF(x+w*.79, cy-22, w*.21, 30)
        label(p, box, pressure, role, "title.sm" if w > 486 else "md", weight="semibold")
        value, state = self._at(key, "pressure")
        rail(p, QRectF(box.x(), cy+14, box.width(), 5), value if state == "valid" else None,
             0, self._config["scale_psi"], filled=True, role=role)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        box = self._boxes().get(self._selected)
        if box and event.button() == Qt.LeftButton and box.contains(event.position()):
            self._expand(.36 <= (event.position().x()-box.x())/max(1, box.width()) < .76)

    def _draw_footer(self, p, box):
        if self._selected is not None:
            fields = ("fluid", "pump", "valve", "pressure") if self._config["show_isolation"] else (
                "fluid", "pump", "pressure")
            caption = "    /    ".join(self._name(k) for k in fields)
            label(p, box, self._sources(self._selected) if self._expanded else caption,
                  "text.secondary", "sm", align=Qt.AlignLeft)


class AircraftElectrical(IndexedSelection, PanelInstrument):
    """只读发电机和母线。触点、联络状态与实际电参量独立输入。"""

    selection_changed = Signal(str, arguments=["node_id"])
    _title = "A44"
    _fields = {"sources": "str[]", "volts": "v[]", "amps": "a[]", "freq": "hz[]?", "contacts": "str[]", "tie": "str", "buses": "str[]"}
    _defaults = {"topology": "dual_ac", "bus_ids": (), "current_types": ()}
    _choices = {"topology": ("dual_ac", "dual_dc", "mixed")}
    _id_column = "sources"
    _minimum = (240, 230)
    _preferred = (636, 300)

    def _validate_config(self, options):
        buses, types = options["bus_ids"], options["current_types"]
        if (not isinstance(buses, tuple) or not all(isinstance(v, str) and v for v in buses)
                or len(buses) != len(set(buses)) or not isinstance(types, tuple)
                or not all(v in ("ac", "dc") for v in types)
                or (options["topology"] == "mixed" and (not types or len(types) != len(buses)))):
            raise ValueError("请提供唯一的母线编号和一一对应的电流类型")

    def _configured(self, previous):
        self._accessible()

    def _bus(self, key):
        ids = self._config["bus_ids"]
        i = self._index[key]
        return ids[i] if i < len(ids) else self._text("unknown")

    def _type(self, key):
        top = self._config["topology"]
        if top != "mixed":
            return top[-2:]
        types = self._config["current_types"]
        i = self._index[key]
        return types[i] if i < len(types) else ""

    def _contact(self, key):
        value, state = self._at(key, "contacts") if key is not None else (
            self._value("tie"), self.quality("tie"))
        return {"CLOSED": True, "OPEN": False}.get(value.upper()) if state == "valid" else None

    def _observed(self, key, field):
        value, state = self._at(key, field)
        return value if state == "valid" else self._text(state)

    def _measurements(self, key):
        kind = self._type(key)
        return (self._text("bus_"+kind) if kind else self._text("unknown"), self._cell(key, "volts"),
                self._cell(key, "amps"), self._cell(key, "freq") if kind == "ac" else "")

    def _summary(self):
        k = self._selected
        if k is None:
            return super()._summary()
        return " · ".join(filter(None, (k, *self._measurements(k), self._name("contacts"),
                                         self._observed(k, "contacts"), self._bus(k), self._observed(k, "buses"),
                                         self._name("tie"), self._format("tie"))))

    def _boxes(self):
        if not self._index:
            return {}
        gap = T("layout.inline.gap")
        w, h = self.width()-2*gap, self.height()-2*gap-38
        vertical = self.width() < 456
        count = min(len(self._index), max(1, int(h//78 if vertical else w//200)))
        keys = tuple(self._index)
        start = min(len(keys)-count, keys.index(self._selected)//count*count)
        if vertical:
            return {k: QRectF(gap, gap+i*h/count, w, h/count) for i, k in enumerate(keys[start:start+count])}
        return {k: QRectF(gap+i*w/count, gap, w/count, h) for i, k in enumerate(keys[start:start+count])}

    def _draw(self, p, area):
        boxes = self._boxes()
        if not boxes:
            super()._draw(p, area)
            return
        compact = area.width() < 456
        for k, box in boxes.items():
            role = "instrument.actual" if k == self._selected else "text.primary"
            kind, volts, amps, freq = self._measurements(k)
            bus = self._bus(k)+"  "+self._observed(k, "buses")
            contact = self._contact(k)
            position = self._observed(k, "contacts")
            x, y, w, h = box.getRect()
            if compact:
                if k == self._selected:
                    p.fillRect(box, ink("primary.subtle"))
                for i, text in enumerate((k+" · "+kind+" · "+position, "   ".join((volts, amps, freq)), bus)):
                    label(p, QRectF(x, y+i*h/3, w, h/3), text, role if i != 1 else "text.primary",
                          "sm" if h < 95 else "md", weight="medium")
                continue
            center = QPointF(x+w*.33, y+h*.21)
            r = min(h*.17, w*.15)
            p.setPen(pen(role, 2))
            p.setBrush(ink("bg.muted"))
            p.drawEllipse(disc(center, r))
            label(p, disc(center, r-3), k, role, "title.sm", weight="semibold")
            for i, text in enumerate((" · ".join((kind, volts)), amps, freq)):
                label(p, QRectF(x+w*.51, y+h*(.02+i*.13), w*.48, h*.13), text, "text.primary",
                      "md" if w > 250 else "sm", align=Qt.AlignLeft)
            a = QPointF(center.x(), y+h*.52-12)
            b = a+QPointF(0, 24)
            bottom = QPointF(center.x(), y+h*.74)
            route = role if contact is True else "text.secondary"
            p.setPen(pen(route, 2, dashed=contact is None))
            p.drawLine(center+QPointF(0, r), a)
            p.drawLine(b, bottom)
            breaker(p, a, b, contact, route)
            label(p, QRectF(x+w*.5, y+h*.45, w*.48, h*.16), position,
                  "text.secondary", "sm", align=Qt.AlignLeft)
            bus_state, quality = self._at(k, "buses")
            live = quality == "valid" and bus_state.upper() == "ON"
            p.setPen(pen(role if live else "border.strong", 5, dashed=quality != "valid"))
            p.drawLine(QPointF(x+w*.1, bottom.y()), QPointF(x+w*.90, bottom.y()))
            label(p, QRectF(x, bottom.y()+4, w, h*.25-4), bus, role, "title.sm", weight="medium")
        if not compact and len(boxes) == len(self._index) == 2:
            a, b = boxes.values()
            y = a.y()+a.height()*.74
            breaker(p, QPointF(a.right()-a.width()*.1, y), QPointF(b.x()+b.width()*.1, y),
                         self._contact(None), "instrument.draft")
        pos = tuple(self._index).index(self._selected)+1
        footer = self._name("tie")+"  "+(
            self._format("tie") if self.quality("tie") == "valid" else self._text(self.quality("tie")))
        note = f"‹  {pos} / {len(self._index)}  ›    " if len(boxes) < len(self._index) else ""
        label(p, QRectF(6, area.bottom()-40, area.width()-12, 34), note+(
            self._summary() if self._expanded else footer), "text.secondary", "sm")


class IceProtection(AirframeOverview, PanelInstrument):
    """防冰区和独立结冰探测。选择防护不会改变任何反馈或探测结果。"""

    selection_changed = Signal(str, arguments=["zone"])
    _title = "A45"
    _fields = {"zones": "str[]", "selected": "bool[]", "status": "str[]", "ice": "str"}
    _id_column = "zones"
    _foot_height = 76
    _defaults = {"layout": "twin", "show_detector": True, "positions": {}}
    _choices = {"layout": ("twin",)}
    _columns = ("zones", "selected", "status")
    _segments = {
        "WING": ((-.11, -.27, -.91, .10), (.11, -.27, .91, .10)),
        "ENG L": ((-.52, -.26, -.45, -.32), (-.45, -.32, -.38, -.26)),
        "ENG R": ((.52, -.26, .45, -.32), (.45, -.32, .38, -.26)),
        "PITOT": ((.10, -.61, .19, -.74),),
    }

    def __init__(self, parent=None, *, clock=None):
        self._probe = False
        super().__init__(parent, clock=clock)

    def _configured(self, previous):
        if not self._config["show_detector"]:
            self._probe = False
        super()._configured(previous)

    def _changed(self, previous):
        if self.frame() is None:
            self._probe = False
        super()._changed(previous)

    def _style(self, key):
        status, state = self._at(key, "status")
        if state != "valid":
            return "text.secondary", True
        status = status.upper()
        if status in ("HEAT", "ON", "CYCLE"):
            return "instrument.actual", status == "CYCLE"
        return ("warning" if status in ("FAULT", "FAIL") else "text.secondary"), False

    def _readout(self, key, column):
        if column == 0:
            return key, "instrument.actual" if key == self._selected else "text.primary"
        field = self._columns[column]
        value, state = self._at(key, field)
        if state != "valid":
            return self._text(state), "text.secondary"
        if column == 1:
            return self._text("on" if value else "off"), "text.primary"
        return value, self._style(key)[0]

    def _explain(self):
        key = self._selected
        if key is None:
            return self._text("empty")
        status, state = self._at(key, "status")
        if state == "valid" and status.upper() in ("CYCLE", "HEAT"):
            detail = self._text("ice_cycle" if status.upper() == "CYCLE" else "ice_heat")
        else:
            detail = self._readout(key, 2)[0]
        return " · ".join((key, detail, origin(self, "status", self._index[key])))

    def _detector(self):
        if not self._config["show_detector"]:
            return ""
        text = self._format("ice") if self.quality("ice") == "valid" else self._text(self.quality("ice"))
        return " ".join((self._name("ice"), text, origin(self, "ice") if self._probe else "")).strip()

    def _summary(self):
        if self._probe:
            return self._detector()
        if self._selected is None:
            return self._detector() or self._text("empty")
        return " · ".join(filter(None, (self._explain(), self._name("selected"),
                                         self._readout(self._selected, 1)[0], self._detector())))

    def _probe_focus(self, value):
        self._probe = value and self._config["show_detector"]
        self._accessible()
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_End and self._config["show_detector"]:
            self._probe_focus(True)
        elif self._probe and event.key() in (Qt.Key_Enter, Qt.Key_Return):
            return
        else:
            self._probe_focus(False)
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if (event.button() == Qt.LeftButton and self._config["show_detector"] and
                event.position().y() >= self.height()-38 and event.position().x() >= self._plane().width()):
            self._probe_focus(True)
            return
        self._probe_focus(False)
        super().mousePressEvent(event)

    def _draw_footer(self, p, box):
        if self._expanded and not self._probe:
            label(p, box.adjusted(0, -20, 0, -32), self._explain(), "text.secondary", "sm")
        if self._config["show_detector"]:
            value = self._value("ice", trusted=True)
            role = "warning" if value and value.upper() == "DETECTED" else "text.primary"
            p.setPen(pen("focus" if self._probe else role, 1.5))
            p.setBrush(ink("bg.muted"))
            p.drawRoundedRect(box.adjusted(0, 3, 0, -1), T("radius.sm"), T("radius.sm"))
            label(p, box, self._detector(), role, "md", weight="medium")


class MachReadout(DataLayer):
    """独立的马赫数刻度。不会按空速或温度推算马赫数。"""

    _title = "A13"
    _hosts = ("A01",)
    _fields = {"mach": "float", "limit": "float?", "source": "str"}
    _defaults = {"digits": 3, "scale": (.5, .9)}
    _limits = {"digits": (0, 6)}
    _hover = False

    def _validate_config(self, options):
        if type(options["digits"]) is not int or not interval(options["scale"], positive=True):
            raise ValueError("马赫数使用非负刻度和整数小数位")

    def _label(self, field):
        return self._text(field, self._text("A13."+field))

    def _formatted(self, field):
        value = self._value(field)
        if value is None:
            return self._text(self.quality(field))
        if field == "source":
            return value
        return f"{value:.{self._config['digits']}f}"

    def _summary(self):
        return " · ".join(self._label(f)+" "+self._formatted(f) for f in self._fields)

    def _bar(self):
        host = self._host()
        pad = min(host.width()*.14, 34)
        return QRectF(pad, host.height()*.56, max(1., host.width()-2*pad), 8)

    def _position(self, field):
        value = self._value(field)
        lo, hi = self._config["scale"]
        if value is None or not lo <= value <= hi:
            return None
        bar = self._bar()
        return bar.left()+(value-lo)/(hi-lo)*bar.width()

    def _changed(self):
        self._hover = False

    def _deselect(self):
        self._hover = False

    def _input(self, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Enter, Qt.Key_Return, Qt.Key_Escape):
            self._hover = not self._hover and event.key() != Qt.Key_Escape
            return True
        if event.type() == QEvent.MouseMove:
            x = self._position("limit")
            self._hover = x is not None and self._bar().adjusted(-12, -18, 12, 18).contains(
                event.position()) and abs(event.position().x()-x) <= self._host()._hit_size()/2
            return True
        return False

    def _paint(self, p):
        bar = self._bar()
        host = self._host()
        w, h = host.width(), host.height()
        lo, hi = self._config["scale"]
        mach, limit = self._value("mach"), self._value("limit")
        for i, key in enumerate(("mach", "limit")):
            role = "instrument.draft" if i else "instrument.actual"
            box = QRectF(w*.5*i+6, h*.065, w*.5-12, h*.14)
            label(p, box, self._label(key), "text.secondary", "md" if w >= 320 else "sm")
            label(p, QRectF(box.x(), box.bottom(), box.width(), h*.22), self._formatted(key), role,
                  "display" if w >= 320 else "title.sm", weight="semibold")
        rail(p, bar, mach, lo, hi, limit=limit, filled=True)
        if mach is not None:
            x = bar.left()+max(0., min(1., (mach-lo)/(hi-lo)))*bar.width()
            marker(p, QPointF(x, bar.y()-4), 0, 0, 6)
        count = 8 if w > 570 else 4 if w > 326 else 2
        digits = min(6, max(2, self._config["digits"]-1))
        for i in range(count+1):
            x = bar.left()+i/count*bar.width()
            p.setPen(pen("text.secondary"))
            p.drawLine(QPointF(x, bar.bottom()+4), QPointF(x, bar.bottom()+10))
            if w > 260 or i in (0, count):
                label(p, QRectF(x-30, bar.bottom()+10, 60, 22),
                      f"{lo+(hi-lo)*i/count:.{digits}f}", "text.secondary", "sm")
        details = self._label("source")+"  "+self._formatted("source")
        row = QRectF(6, h-27, w-12, 24)
        if self._hover:
            p.fillRect(row, ink("primary.subtle"))
        label(p, row, details, "instrument.draft" if self._hover else "text.secondary", "sm")


class LoadFactor(DataInstrument):
    """按宿主当前统计窗口绘制带符号过载和峰值，不在控件中积累历史。"""

    _title = "A15"
    _fields = {"normal_g": "float", "min_g": "float", "max_g": "float", "window": "s"}
    _defaults = {"scale": (-3, 6), "show_peaks": True}
    _minimum = (218, 192)
    _preferred = (524, 304)
    _hover = None

    def _validate_config(self, options):
        if not interval(options["scale"]):
            raise ValueError("过载标尺端点应递增")

    def _configured(self, previous):
        self._hover = None
        self._accessible()

    def _changed(self, previous):
        self._hover = None

    def _format(self, field):
        value = self._value(field)
        if value is not None and field != "window":
            return f"{value:+g} "+self._text("unit.g", "g")
        return super()._format(field)

    def _summary(self):
        return super()._summary() if self._config["show_peaks"] else self._describe("normal_g")

    def _boxes(self):
        gap = T("layout.inline.gap")
        rect = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        wide = rect.width() >= 390 and rect.height() >= 154
        face = rect.adjusted(0, 0, -min(200, rect.width()*.4), 0) if wide else QRectF()
        side = rect.adjusted(face.width()+gap, 0, 0, 0) if wide else rect
        fields = ("normal_g", "max_g", "min_g") if self._config["show_peaks"] else ("normal_g",)
        step = min(94, side.height()/len(fields))
        top = side.center().y()-len(fields)*step/2
        return face, {k: QRectF(side.x(), top+i*step, side.width(), step) for i, k in enumerate(fields)}

    def _peak_lines(self):
        if not self._config["show_peaks"]:
            return {}
        face = self._boxes()[0]
        r = min(face.width(), face.height())*.45
        low, high = self._config["scale"]
        result = {}
        for key in ("min_g", "max_g"):
            value = self._value(key, trusted=True)
            if r > 8 and value is not None and low <= value <= high:
                angle = -126+252*(value-low)/(high-low)
                result[key] = (polar(face.center(), r*.82, angle), polar(face.center(), r+5, angle))
        return result

    def mouseMoveEvent(self, event):
        best, key = self._hit_size()/2, None
        for field, (a, b) in self._peak_lines().items():
            d = event.position()-(a+b)*.5
            length = hypot(d.x(), d.y())
            if length < best:
                best, key = length, field
        self._hover = key
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = None
        self.update()
        super().leaveEvent(event)

    def _draw(self, p, area):
        face, cells = self._boxes()
        if not face.isEmpty():
            c = face.center()
            r = min(face.width(), face.height())*.45
            value = self._value("normal_g", trusted=True)
            lo, hi = self._config["scale"]
            count = int(hi-lo) if 1 <= hi-lo <= 12 and (hi-lo)%1 == 0 else 6
            gauge(p, c, r, value, lo, hi, start=-126, sweep=252, count=count*4, major=4, needle=True)
            for i in range(count+1):
                if r < 96 and i%2 and i != count:
                    continue
                angle = -126+252*i/count
                pt = polar(c, r*.69, angle)
                label(p, QRectF(pt.x()-19, pt.y()-11, 38, 22), f"{lo+(hi-lo)*i/count:g}",
                      "text.secondary", "sm")
            for key, (a, b) in self._peak_lines().items():
                p.setPen(pen("instrument.draft", 4 if self._hover == key else 2))
                p.drawLine(a, b)
            label(p, QRectF(c.x()-r*.55, c.y()+r*.20, 1.1*r, 32),
                  self._format("normal_g") if value is not None else self._text(self.quality("normal_g")),
                  "instrument.actual", "title.md", weight="semibold")
        for key, row in cells.items():
            name = self._name(key)
            if key != "normal_g":
                name += " / "+(self._format("window") if self.quality("window") == "valid"
                               else self._text(self.quality("window")))
            readout(self, p, row, key, wide=True, caption=name, selected=key == self._hover,
                    role="instrument.actual" if key == "normal_g" else "instrument.draft")


class AirTemperature(AxisSelection, DataInstrument):
    """共用温标和参考线的独立温度探头。输入及配置端点始终使用摄氏度。"""

    selection_changed = Signal(str, arguments=["channel"])
    _title = "A16"
    _fields = {"oat": "celsius", "sat": "celsius", "tat": "celsius", "probes": "str[]"}
    _defaults = {"unit": "C", "scale": (-50, 20)}
    _choices = {"unit": ("C", "F")}
    _axes = ("oat", "sat", "tat")
    _minimum = (246, 206)
    _preferred = (596, 274)

    def _validate_config(self, options):
        if not interval(options["scale"]):
            raise ValueError("温度范围需要递增的端点")

    def _configured(self, previous):
        self._accessible()

    def _probe(self, key):
        values = sequence(self._value("probes", trusted=True))
        i = self._axes.index(key)
        if i >= len(values):
            return self._text(self.quality("probes") if self.quality("probes") != "valid" else "missing")
        name, state = member(values[i], "str", self._now(), trusted=True)
        return name if name is not None else self._text(state)

    def _convert(self, value):
        return value*1.8+32 if self._config["unit"] == "F" else value

    def _unit(self, field):
        if field in self._axes:
            symbol = "°"+self._config["unit"]
            return self._text("unit."+field, self._text("unit."+symbol, symbol))
        return super()._unit(field)

    def _format(self, field):
        value = self._value(field)
        if field in self._axes and value is not None:
            return f"{self._convert(value):+g} "+self._unit(field)
        if field == "probes":
            return " · ".join(self._probe(k) for k in self._axes)
        return super()._format(field)

    def _summary(self):
        return self._describe(self._selected)+" · "+self._probe(self._selected)

    def keyPressEvent(self, event):
        if not self._details and event.key() == Qt.Key_Space:
            self.set_config(unit="C" if self._config["unit"] == "F" else "F")
            return
        super().keyPressEvent(event)

    def _draw(self, p, area):
        rows = self._rows()
        compact = area.width() < 430
        left, right = 148, area.width()-128
        lo, hi = (self._convert(v) for v in self._config["scale"])
        def x(value):
            return left+(right-left)*max(0., min(1., (value-lo)/(hi-lo)))
        if not compact:
            count = 7 if right-left > 336 else 4 if right-left >= 214 else 2
            values = [lo+i*(hi-lo)/count for i in range(count+1)]
            if lo < 0 < hi:
                values = [v for v in values if abs(x(v)-x(0)) > 38]+[0]
            for v in values:
                px = x(v)
                p.setPen(pen("text.secondary" if v == 0 else "border.strong", 1, dashed=v != 0))
                p.drawLine(QPointF(px, 12), QPointF(px, area.height()-36))
                label(p, QRectF(px-22, area.height()-33, 44, 24), f"{v:.4g}", "text.secondary", "sm")
        for key, row in rows.items():
            selected = key == self._selected
            role = "instrument.actual" if selected else "text.primary"
            name = QRectF(row.x(), row.y()+2, 126 if not compact else row.width()*.50, row.height()-4)
            if selected:
                p.setPen(pen("focus"))
                p.setBrush(ink("primary.subtle"))
                p.drawRoundedRect(name, T("radius.sm"), T("radius.sm"))
            label(p, name.adjusted(3, 0, -3, -name.height()*.43), self._name(key), role, "md", weight="medium")
            label(p, name.adjusted(3, name.height()*.48, -3, 0), self._probe(key), "text.secondary", "sm")
            value = self._value(key, trusted=True)
            if value is not None and not compact:
                pt = QPointF(x(self._convert(value)), row.center().y())
                p.setPen(pen(role, 6))
                p.drawLine(QPointF(x(0), pt.y()), pt)
                p.setPen(pen(role, 2))
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(pt, 6))
            text = self._format(key) if value is not None else self._text(self.quality(key))
            label(p, row.adjusted(row.width()*.5 if compact else row.width()-110, 0, -4, 0), text, role,
                  "title.sm" if compact else "title.md", weight="semibold", align=Qt.AlignRight)
        if compact:
            label(p, QRectF(0, area.height()-30, area.width(), 26),
                  f"{lo:g} – {hi:g} "+self._unit(self._selected), "text.secondary", "sm")


class RadioMagneticIndicator(IndexedSelection, DataInstrument):
    """机头朝上的双针罗盘。只有与航向同基准的绝对方位才转换至卡面。"""

    selection_changed = Signal(str, arguments=["source"])
    _title = "A19"
    _fields = {"heading": "deg", "bearings": "deg[]", "stations": "str[]", "sources": "str[]", "reference": "str"}
    _defaults = {"needle_styles": ("single", "double")}
    _id_column = "sources"
    _minimum = (254, 250)
    _preferred = (570, 322)

    def _validate_config(self, options):
        styles = options["needle_styles"]
        if not isinstance(styles, tuple) or len(styles) != 2 or set(styles) != {"single", "double"}:
            raise ValueError("两路需分别配置单针与双针")

    def _configured(self, previous):
        self._accessible()

    def _identifiers(self):
        for key, index in super()._identifiers():
            if index < 2:
                yield key, index

    def _reference(self, key=None):
        ref = self._value("reference", trusted=True)
        field = "heading" if key is None else "bearings"
        col = self._channels.readings[field]
        explicit = col.reference
        if key is not None:
            i = self._index[key]
            values = sequence(col.value)
            if i < len(values):
                item = getattr(values[i], "reference", "")
                if explicit and item and item != explicit:
                    return ""
                explicit = item or explicit
        return ref if ref and (not explicit or ref == explicit) else ""

    def relative_bearing(self, source: str) -> float | None:
        """按接收机编号返回相对机头的有向短弧。无共同基准则不画该针。"""
        if source not in self._index:
            return None
        bearing, status = self._at(source, "bearings")
        heading = self._value("heading", trusted=True)
        if (status != "valid" or heading is None or not self._reference()
                or self._reference() != self._reference(source)):
            return None
        return delta(bearing, heading)

    def _angle_text(self, key):
        value, state = ((self._value("heading"), self.quality("heading")) if key is None
                        else self._at(key, "bearings"))
        if state != "valid":
            return self._text(state)
        ref = self._reference(key)
        if not ref:
            return self._text("ref_mismatch")
        return f"{round(value)%360:03d}"+self._text("unit.deg", "°")+" "+ref

    def _channel(self, key):
        style = self._config["needle_styles"][self._index[key]]
        return self._text("needle_"+style)+"  "+key+" / "+self._cell(key, "stations")

    def _summary(self):
        parts = [self._name("heading")+" "+self._angle_text(None)]
        if self._selected is not None:
            parts.extend((self._channel(self._selected), self._angle_text(self._selected)))
        else:
            parts.append(self._text("empty"))
        return " · ".join(parts)

    def _layout(self):
        gap = T("layout.inline.gap")
        return split(QRectF(self.rect()).adjusted(gap, gap, -gap, -gap), 3, side=216, breakpoint=446)

    def _boxes(self):
        cells = self._layout()[1]
        return {k: cells[i+1] for k, i in self._index.items()}

    def _draw(self, p, area):
        face, boxes, wide = self._layout()
        center, r = face.center(), min(face.width(), face.height())*.45
        heading = self._value("heading", trusted=True)
        if heading is not None and self._reference():
            compass_ring(self, p, center, r, origin=heading%360)
            marker(p, center, 0, r, 5, role="text.primary")
        else:
            label(p, face, self._angle_text(None), "text.secondary")
        for i in range(3):
            box = boxes[i]
            key = next((k for k, j in self._index.items() if j == i-1), None)
            if i and key is None:
                label(p, box, self._text("missing"), "text.secondary")
                continue
            style = self._config["needle_styles"][i-1] if i else ""
            role = ("text.primary" if not i else
                    "instrument.actual" if style == "single" else "instrument.draft")
            selected = i > 0 and key == self._selected
            if selected:
                p.fillRect(box, ink("primary.subtle"))
            title = self._name("heading") if not i else (self._channel(key) if wide else key)
            label(p, box.adjusted(2, 0, -2, -box.height()*.54), title, "text.secondary", "sm")
            label(p, box.adjusted(2, box.height()*.40, -2, 0), self._angle_text(key), role,
                  "title.lg" if wide else "md", weight="semibold")
            angle = self.relative_bearing(key) if i else None
            if angle is None or r < 16:
                continue
            p.save()
            p.translate(center)
            p.rotate(angle)
            p.setPen(pen(role, 2.5 if selected else 1.5))
            for offset in ((0,) if style == "single" else (-3, 3)):
                p.drawLine(QPointF(offset, r*.64), QPointF(offset, -r*.69+5))
            marker(p, QPointF(), 180, -r*.69, 6, role=role)
            p.setBrush(ink("bg.base"))
            p.setPen(pen("text.primary"))
            p.drawEllipse(disc(QPointF(), 4))
            p.restore()


class NavigationPerformance(DataInstrument):
    """按航段对照性能。没有完整可信的同航段输入时保留单值而撤下比较条。"""

    _title = "A22"
    _fields = {"leg": "str", "rnp": "nm", "anp": "nm?", "monitor": "str"}
    _defaults = {"scale_nm": .5, "digits": 2}
    _limits = {"scale_nm": (.000001, 1e6), "digits": (0, 6)}
    _minimum = (236, 188)
    _preferred = (552, 246)

    def __init__(self, parent=None, *, clock=None):
        self._previous_leg = None
        self._old = set()
        self._hover = False
        super().__init__(parent, clock=clock)

    def _validate_config(self, options):
        if type(options["digits"]) is not int:
            raise ValueError("小数位使用整数")

    def _configured(self, previous):
        self._accessible()

    def _changed(self, previous):
        leg = self._value("leg", trusted=True)
        if self.data() is None:
            self._old.clear()
        elif self.data() is not previous:
            for field in ("anp", "rnp", "monitor"):
                item = self.data().get(field)
                if not (getattr(item, "sequence", None) is not None and previous is not None
                        and item is previous.get(field)):
                    self._old.discard(field)
                elif leg != self._previous_leg:
                    self._old.add(field)
        self._previous_leg = leg
        self._accessible()

    def _describe(self, field):
        if field in self._old:
            return self._name(field)+" "+self._text("stale")
        if field in ("anp", "rnp") and self.quality(field) == "valid" and self._amount(field) is None:
            return self._name(field)+" "+self._text("invalid")
        return super()._describe(field)

    def _amount(self, key):
        value = self._value(key, trusted=True)
        return value if key not in self._old and value is not None and value >= 0 else None

    def _format(self, field):
        if field in self._old:
            return self._text("stale")
        if field not in ("anp", "rnp"):
            return super()._format(field)
        value = self._amount(field)
        if value is None:
            state = self.quality(field)
            return self._text("invalid" if state == "valid" else state)
        return f"{value:.{self._config['digits']}f} "+self._unit(field)

    def comparison(self) -> tuple[float, float] | None:
        """返回同一航段的 ANP 和 RNP 海里值。不会据此推断监视或合规状态。"""
        anp, rnp = self._amount("anp"), self._amount("rnp")
        if self._value("leg", trusted=True) and anp is not None and rnp is not None:
            return anp, rnp
        return None

    def _heading(self):
        return QRectF(12, 8, self.width()*(.9 if self.width() < 400 else .57), 32)

    def mouseMoveEvent(self, event):
        self._hover = self._heading().contains(event.position())
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def _draw(self, p, area):
        header = self._heading()
        compact = self.width() < 400 or self.height() < 170
        if self._hover:
            p.fillRect(header, ink("primary.subtle"))
        label(p, header, self._format("leg"), "text.primary", "title.md", align=Qt.AlignLeft, weight="semibold")
        status = QRectF(12, area.bottom()-40, area.width()-24, 32) if compact else QRectF(
            header.right(), 8, area.width()-header.right()-12, 32)
        label(p, status, self._format("monitor"), "text.secondary", "md",
              align=Qt.AlignCenter if compact else Qt.AlignRight, weight="medium")
        row = QRectF(4, 44, area.width()-8, area.height()-86 if compact else area.height()*.35)
        for i, key in enumerate(("anp", "rnp")):
            cell = QRectF(row.x()+i*row.width()/2, row.y(), row.width()/2, row.height())
            label(p, cell.adjusted(2, 0, -2, -cell.height()*.54), self._name(key), "text.secondary", "sm")
            role = "instrument.actual" if not i else "instrument.draft"
            label(p, cell.adjusted(2, cell.height()*.41, -2, 0), self._format(key),
                  role if self._amount(key) is not None else "text.secondary",
                  "title.sm" if compact else "title.lg", weight="medium")
        if not compact:
            scale = self._config["scale_nm"]
            bar = QRectF(28, area.height()*.69, area.width()-56, 10)
            pair = self.comparison()
            rail(p, bar, pair[0] if pair else None, 0, scale, limit=pair[1] if pair else None, filled=True)
            for i in range(11):
                x = bar.x()+bar.width()*i/10
                p.setPen(pen("text.secondary"))
                p.drawLine(QPointF(x, bar.bottom()+5), QPointF(x, bar.bottom()+(9 if i%2 else 14)))
                if not i%2:
                    label(p, QRectF(x-26, bar.bottom()+14, 52, 20), f"{scale*i/10:.4g}", "text.secondary", "sm")


class AudioSelector(IntentEditor, PanelInstrument):
    """多路监听状态和选择意图。无音频设备访问，发射与接收状态由应用提供。"""

    monitor_requested = Signal(str, bool, arguments=["channel", "enabled"])
    _title = "A25"
    _fields = {"mic": "str", "monitors": "str[]", "receiving": "str[]", "isolation": "str", "volume": "pct"}
    _defaults = {"channels": (), "show_volume": True, "read_only": False}
    _minimum = (268, 248)
    _preferred = (625, 312)

    def __init__(self, parent=None, *, clock=None):
        self._channel = None
        super().__init__(parent, clock=clock)

    def _validate_config(self, options):
        names = options["channels"]
        if (not isinstance(names, tuple) or not all(isinstance(k, str) and k for k in names)
                or len(names) != len(set(names))):
            raise ValueError("监听通道必须使用唯一的非空标识")

    def _configured(self, previous):
        names = self._config["channels"]
        if self._channel not in names:
            self._channel = names[0] if names else None
        super()._configured(previous)

    def selected_channel(self) -> str | None:
        """当前键盘焦点所在通道。"""
        return self._channel

    def _context_fields(self):
        return "mic", "monitors", "isolation"

    def _names(self, data):
        if not isinstance(data, tuple):
            return None
        result = set()
        for value in data:
            name, state = member(value, "str", self._now(), trusted=True)
            if not name or state != "valid":
                return None
            result.add(name)
        return result

    def _flag(self, key, field):
        value = self._value(field, trusted=True)
        if field == "mic":
            return value == key if value is not None else None
        names = self._names(value)
        return key in names if names is not None else None

    def _available(self):
        return self._channel is not None and self._flag(self._channel, "monitors") is not None

    def _matches_applied(self, get):
        channel, enabled = self._draft
        names = self._names(get("monitors"))
        return (names is not None and (channel in names) == enabled and
                get("mic") == self._value("mic", trusted=True) and
                get("isolation") == self._value("isolation", trusted=True))

    def _send(self, value):
        self.monitor_requested.emit(*value)

    def _toggle(self):
        if not self._can_edit():
            return
        if self._draft is not None and self._draft[0] == self._channel:
            self.cancel_edit()
        else:
            self._stage((self._channel, not self._flag(self._channel, "monitors")))

    def _focus(self, channel):
        if channel != self._channel:
            self.cancel_edit()
            self._channel = channel
            self._accessible()
            self.update()

    def keyPressEvent(self, event):
        key = event.key()
        names = self._config["channels"]
        if names and key in (Qt.Key_Up, Qt.Key_Left, Qt.Key_Right, Qt.Key_Down):
            i = names.index(self._channel)
            self._focus(names[(i+(-1 if key in (Qt.Key_Up, Qt.Key_Left) else 1))%len(names)])
        elif key == Qt.Key_Space and not event.isAutoRepeat():
            self._toggle()
        else:
            super().keyPressEvent(event)

    def _boxes(self):
        names = self._config["channels"]
        if not names:
            return {}
        gap = T("layout.inline.gap")
        compact = self.width() < 458
        w, h = self.width()-gap*2, self.height()-122
        count = min(len(names), max(1, int(h//self._hit_size() if compact else (w-110)//86)))
        start = min(len(names)-count, names.index(self._channel)//count*count)
        if compact:
            return {k: QRectF(gap, 52+i*h/count, w, h/count) for i, k in enumerate(names[start:start+count])}
        step = (w-110)/count
        return {k: QRectF(gap+110+i*step, 10, step, h+42) for i, k in enumerate(names[start:start+count])}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for key, box in self._boxes().items():
                if box.contains(event.position()):
                    self._focus(key)
                    if self.width() < 458 or .5 <= (event.position().y()-box.y())/box.height() <= .75:
                        self._toggle()
                    return
        super().mousePressEvent(event)

    def _format(self, field):
        if field in ("monitors", "receiving"):
            names = self._names(self._value(field, trusted=True))
            if names is not None:
                return ", ".join(sorted(names)) or self._text("off")
            return self._text("invalid" if self.quality(field) == "valid" else self.quality(field))
        return super()._format(field)

    def _draft_status(self):
        if self._draft is None:
            return self._status()
        name, enabled = self._draft
        state = self._text("on" if enabled else "off")
        return " · ".join((self._text("audio_draft"), name+" "+state, self._status()))

    def _summary(self):
        return " · ".join(filter(None, (self._channel, PanelInstrument._summary(self), self._draft_status())))

    def _lamp(self, p, point, field, value):
        if value is None:
            label(p, disc(point, 11), "?", "text.secondary")
            return
        role = "instrument.actual" if value else "border.strong"
        p.setPen(pen(role, 2))
        p.setBrush(Qt.NoBrush)
        if field == "mic":
            p.drawEllipse(disc(point, 8))
            if value:
                p.setBrush(ink(role))
                p.drawEllipse(disc(point, 3))
        elif field == "monitors":
            p.drawRoundedRect(disc(point, 8), 2, 2)
            if value:
                p.drawPolyline(QPolygonF([point+QPointF(x, y) for x, y in ((-5, 0), (-1, 4), (5, -4))]))
        else:
            for i, h in enumerate((4, 7, 11, 6, 3)):
                v = h if value else 2
                px = point.x()+(i-2)*4
                p.drawLine(QPointF(px, point.y()-v), QPointF(px, point.y()+v))

    def _draw(self, p, area):
        boxes = self._boxes()
        if not boxes:
            label(p, area, self._text("empty"), "text.secondary")
            return
        narrow = self.width() < 458
        sample = next(iter(boxes.values()))
        cols = ("mic", "monitors", "receiving")
        label(p, QRectF(4, 4, 104, 40), self._format("isolation"), "instrument.actual", weight="medium")
        for i, field in enumerate(cols):
            pos = (QRectF(area.width()*(.34+i*.21), 6, area.width()*.21, 36) if narrow else
                   QRectF(4, sample.y()+(i+1)*sample.height()/4, 106, sample.height()/4))
            label(p, pos, self._name(field), "text.secondary", "sm")
        for key, box in boxes.items():
            if key == self._channel:
                p.setPen(pen("focus"))
                p.setBrush(ink("primary.subtle"))
                p.drawRoundedRect(box.adjusted(2, 2, -2, -2), T("radius.sm"), T("radius.sm"))
            name = (box.adjusted(0, 0, -box.width()*.68, 0) if narrow else
                    box.adjusted(0, 0, 0, -box.height()*.75))
            label(p, name, key, weight="semibold")
            for i, field in enumerate(cols):
                center = QPointF(area.width()*(.445+i*.21), box.center().y()) if narrow else QPointF(
                    box.center().x(), box.top()+(i+1.5)*box.height()/4)
                self._lamp(p, center, field, self._flag(key, field))
        if self._config["show_volume"]:
            y = self.height()-50
            value = self._value("volume", trusted=True)
            text = self._text("audio_muted") if value == 0 else self._format("volume")
            label(p, QRectF(4, y-14, 92, 28), self._name("volume"), "text.secondary", "sm")
            rail(p, QRectF(98, y-3, self.width()-190, 6), value, 0, 100, filled=True)
            label(p, QRectF(area.right()-90, y-14, 88, 28), text, weight="medium")
        label(p, QRectF(4, area.bottom()-28, area.width()-8, 24), self._draft_status(),
              "instrument.draft" if self._draft else "text.secondary", "sm")


class AutothrottleStatus(RecordRows, DataInstrument):
    """自动油门模式与各台反馈。仅接通且量纲一致时出现有效目标。"""

    selection_changed = Signal(str, arguments=["engine_id"])
    _title = "A28"
    _fields = {"state": "str", "mode": "str", "unit": "str", "targets": "float[]", "actual": "float[]", "ids": "str[]"}
    _defaults = {"range_pct": 110, "show_actual": True, "speed_max": None}
    _limits = {"range_pct": (.01, 1e6)}
    _record_key = ""
    _row_height = 62
    _compact_width = 0
    _preferred = (626, 270)

    def _validate_config(self, options):
        speed = options["speed_max"]
        if speed is not None and (not finite(speed) or speed <= 0):
            raise ValueError("速度量程需要正数")

    def _heading(self):
        return " · ".join(self._format(k) for k in ("state", "mode", "unit"))

    def _speed_mode(self):
        mode = self._value("mode", trusted=True)
        return bool(mode and mode.upper() in ("SPD", "SPEED", "IAS", "MACH"))

    def _scale(self):
        if self._speed_mode():
            return self._config["speed_max"]
        return self._config["range_pct"] if self._value("unit", trusted=True) in ("%", "pct") else None

    def _item(self, key, field):
        if field == "targets" and ((self._value("state", trusted=True) or "").upper() != "ENGAGED"
                                   or not self._value("mode", trusted=True)):
            return None, self._text("blank")
        value, state = self._at(key, field)
        if state != "valid":
            return None, self._text(state)
        unit = self._value("unit", trusted=True)
        reading = self._channels.readings[field]
        item = sequence(reading.value)[self._index[key]]
        units = [reading.unit, getattr(item, "unit", "")]
        if not unit or any(u and u != unit for u in units):
            return None, self._text("invalid")
        return value, f"{value:g} "+unit

    def _caption(self):
        return self._text("speed_target" if self._speed_mode() else "thrust_target")

    def _summary(self):
        key = self._selected
        if key is None:
            return super()._summary()
        items = [self._heading(), key, self._caption()+" "+self._item(key, "targets")[1]]
        if self._config["show_actual"]:
            items.append(self._name("actual")+" "+self._item(key, "actual")[1])
        return " · ".join(items)

    def _draw_row(self, p, row, key, selected):
        x, y, w, h = row.getRect()
        role = "instrument.actual" if selected else "text.primary"
        target, end = self._item(key, "targets")
        actual, text = self._item(key, "actual") if self._config["show_actual"] else (None, "")
        scale = self._scale()
        label(p, QRectF(x, y, w*.19, h), key, role, "title.sm", weight="medium")
        width = min(216, w*.78)
        if w > 410 and scale is not None:
            bar = QRectF(x+w*.18, row.center().y()-4, w*.78-width, 8)
            rail(p, bar, actual, 0, scale, filled=True, role=role)
            if target is not None and 0 <= target <= scale:
                px = bar.x()+target/scale*bar.width()
                marker(p, QPointF(px, bar.top()-3), 0, 0, 4, hollow=True)
                p.setPen(pen("instrument.selected", 2))
                p.drawLine(QPointF(px, bar.top()-3), QPointF(px, bar.bottom()+4))
        for i, (name, value) in enumerate(((self._name("actual"), text), (self._caption(), end))):
            if not value:
                continue
            box = QRectF(row.right()-width+i*width/2, y, width/2, h*.5)
            label(p, box, name, "text.secondary", "sm")
            label(p, box.translated(0, h*.43), value, role if i == 0 else "instrument.selected",
                  "title.sm" if w > 420 else "md", weight="medium")

    def _draw_footer(self, p, box):
        if self._expanded and self._selected:
            i = self._index[self._selected]
            text = " · ".join(origin(self, k, i) for k in ("targets", "actual"))
        else:
            unit = self._value("unit", trusted=True)
            scale = self._scale()
            text = f"0 – {scale:g} {unit}" if scale is not None and unit else self._heading()
        label(p, box, text, "text.secondary", "sm", align=Qt.AlignLeft)


class ShaftTorque(DataInstrument):
    """轴扭矩。额定值可信且大于零时才允许在绝对读数和百分比间切换。"""

    unit_changed = Signal(str, arguments=["unit"])
    _title = "A33"
    _fields = {"shaft": "str", "torque_nm": "n_m?", "torque_pct": "pct?", "rated_nm": "n_m?",
               "limit_nm": "n_m?"}
    _defaults = {"unit": "N*m", "max_nm": 2500}
    _choices = {"unit": ("N*m", "%")}
    _limits = {"max_nm": (.01, 1e10)}
    _minimum = (232, 212)
    _preferred = (552, 302)

    def _configured(self, previous):
        self._accessible()

    def _basis(self):
        rated = self._value("rated_nm", trusted=True)
        return rated if rated is not None and rated > 0 else None

    def _values(self):
        torque = self._value("torque_nm", trusted=True)
        percent = self._value("torque_pct", trusted=True)
        rated = self._basis()
        if rated is not None:
            if torque is None and percent is not None and self.quality("torque_nm") == "missing":
                torque = percent/100*rated
            elif percent is None and torque is not None and self.quality("torque_pct") == "missing":
                percent = torque/rated*100
        return tuple(v if finite(v) else None for v in (torque, percent))

    def displayed_unit(self) -> str:
        """当前主读数单位。无法换算时优先保留仍有效的原始读数。"""
        unit = self._config["unit"]
        absolute, ratio = self._values()
        if unit == "%" and ratio is None and absolute is not None:
            return "N*m"
        if unit == "N*m" and absolute is None and ratio is not None:
            return "%"
        return unit

    def _toggle_unit(self):
        if self._basis() is None or None in self._values():
            return
        unit = "%" if self.displayed_unit() == "N*m" else "N*m"
        self.set_config(unit=unit)
        self.unit_changed.emit(unit)

    def _format(self, field):
        if field not in ("torque_nm", "torque_pct"):
            return super()._format(field)
        value = self._values()[int(field == "torque_pct")]
        if value is None:
            return self._text(self.quality(field))
        number = f"{value:.1f}" if field == "torque_pct" else f"{value:g}"
        return number+" "+self._unit(field)

    def _describe(self, field):
        if field == "rated_nm" and self._basis() is None and self.quality(field) == "valid":
            return self._name(field)+" "+self._text("invalid")
        if field in ("torque_pct", "torque_nm") and self.quality(field) == "missing":
            if self._values()[int(field == "torque_pct")] is not None:
                return self._name(field)+" "+self._format(field)
        return super()._describe(field)

    def _summary(self):
        primary = "torque_pct" if self.displayed_unit() == "%" else "torque_nm"
        other = "torque_pct" if primary == "torque_nm" else "torque_nm"
        return " · ".join(filter(None, (self._format("shaft"), self._format(primary), self._format(other),
                                         self._describe("rated_nm"), self._describe("limit_nm"),
                                         self._text("torque_basis") if self._basis() is None else "")))

    def _layout(self):
        rect = QRectF(self.rect()).adjusted(10, 10, -10, -34)
        wide = rect.width() >= 400 and rect.height() > 152
        face = rect.adjusted(0, 0, -min(202, rect.width()*.4), 0) if wide else QRectF()
        side = rect.adjusted(face.width()+4, 0, 0, 0)
        fields = ["torque_nm", "torque_pct", "rated_nm", "limit_nm"]
        if wide:
            fields.remove("torque_pct" if self.displayed_unit() == "%" else "torque_nm")
        h = side.height()/len(fields)
        return face, {k: QRectF(side.x(), side.y()+i*h, side.width(), h) for i, k in enumerate(fields)}

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and not self._details and not event.isAutoRepeat():
            self._toggle_unit()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._details:
            face, rows = self._layout()
            if face.contains(event.position()) or any(row.contains(event.position()) for key, row in rows.items()
                                                      if key.startswith("torque_")):
                self._toggle_unit()
                return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        face, rows = self._layout()
        pct = self.displayed_unit() == "%"
        primary = "torque_pct" if pct else "torque_nm"
        if not face.isEmpty():
            basis = self._basis()
            value = self._values()[int(pct)]
            maximum, limit = self._config["max_nm"], self._value("limit_nm", trusted=True)
            if pct:
                maximum = maximum/basis*100 if basis else 100.
                limit = limit/basis*100 if basis and limit is not None else None
            c, r = face.center(), min(face.width(), face.height())*.45
            if finite(maximum) and maximum > 0:
                gauge(p, c, r, value, 0, maximum, limit=limit if finite(limit) else None, needle=True,
                      start=-126, sweep=252, zone=True)
                for i in range(6):
                    pt = polar(c, r*.66, -126+i*252/5)
                    label(p, QRectF(pt.x()-24, pt.y()-10, 48, 20), f"{maximum*i/5:.4g}",
                          "text.secondary", "sm")
            label(p, QRectF(c.x()-r*.78, c.y()+r*.19, r*1.56, 34), self._format(primary),
                  "instrument.actual", "title.md" if r > 100 else "md", weight="semibold")
        for key, row in rows.items():
            active = key == primary
            title = self._name(key)
            val = self._format(key)
            if key == "limit_nm" and self.quality(key) != "valid":
                val = self._text(self.quality(key))
            if key == "rated_nm" and self._basis() is None:
                val = self._text("invalid" if self.quality(key) == "valid" else self.quality(key))
            role = "instrument.actual" if active or key.startswith("torque_") and not face.isEmpty() else (
                "instrument.draft" if key == "limit_nm" else "text.primary")
            if row.height() >= 58 and not face.isEmpty():
                label(p, row.adjusted(0, 0, 0, -row.height()*.53), title, "text.secondary", "sm")
                label(p, row.adjusted(0, row.height()*.36, 0, 0), val, role, "title.md", weight="medium")
            else:
                if active:
                    p.fillRect(row, ink("primary.subtle"))
                label(p, row.adjusted(4, 0, -row.width()*.55, 0), title, "text.secondary", "sm", align=Qt.AlignLeft)
                label(p, row.adjusted(row.width()*.45, 0, -4, 0), val, role, "md", align=Qt.AlignRight)
        note = self._name("shaft")+" "+self._format("shaft")
        if self._basis() is None:
            note += " · "+self._text("torque_basis")
        label(p, QRectF(4, area.bottom()-33, area.width()-8, 28), note, "text.secondary", "sm")


class PistonPower(PanelInstrument):
    """分别显示转速和进气绝对压力。标定分段与量程独立验证。"""

    selection_changed = Signal(str, arguments=["channel"])
    _title = "A34"
    _fields = {"engine": "str", "speed": "rpm", "map_inhg": "inhg"}
    _defaults = {"rpm_max": 3000, "map_max": 40, "bands": {}}
    _limits = {"rpm_max": (.01, 1e8), "map_max": (.01, 1e6)}
    _axes = {"speed": "rpm_max", "map_inhg": "map_max"}
    _minimum = (220, 368)
    _preferred = (602, 360)

    def __init__(self, parent=None, *, clock=None):
        self._selected = ""
        super().__init__(parent, clock=clock)

    def _validate_config(self, options):
        bands = options["bands"]
        if not isinstance(bands, Mapping) or bands.keys()-self._axes.keys():
            raise ValueError("请按转速和进气绝对压力通道设置标定区间")
        for key, entries in bands.items():
            check_bands(entries)
            if any(b["low"] < 0 or b["high"] > options[self._axes[key]] for b in entries):
                raise ValueError("标定区间超出量程")

    def _configured(self, previous):
        self._accessible()

    def selected_channel(self) -> str:
        """选中项为 speed 或 map_inhg，未选中时为空字符串。"""
        return self._selected

    def _select(self, key):
        if self._selected != key:
            self._selected = key
            self._accessible()
            self.update()
            self.selection_changed.emit(key)

    def _boxes(self):
        gap = T("layout.inline.gap")
        rect = QRectF(self.rect()).adjusted(gap, gap, -gap, -48)
        if self.width() >= 418:
            w = (rect.width()-gap)/2
            return {k: QRectF(rect.x()+i*(w+gap), rect.y(), w, rect.height()) for i, k in enumerate(self._axes)}
        h = (rect.height()-gap)/2
        return {k: QRectF(rect.x(), rect.y()+i*(h+gap), rect.width(), h) for i, k in enumerate(self._axes)}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._details:
            for key, box in self._boxes().items():
                if box.contains(event.position()):
                    self._select(key)
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            step = 1 if event.key() in (Qt.Key_Right, Qt.Key_Down) else -1
            keys = tuple(self._axes)
            i = keys.index(self._selected) if self._selected else (-1 if step > 0 else 0)
            self._select(keys[(i+step)%len(keys)])
        elif event.key() == Qt.Key_Escape and self._selected and not self._details:
            self._select("")
        else:
            super().keyPressEvent(event)

    def _ranges(self):
        key = self._selected
        if not key:
            return self._name("speed")+"  /  "+self._name("map_inhg")
        bands = self._config["bands"].get(key, ())
        return " · ".join(band_text(b, " "+self._unit(key)) for b in bands) or self._text("uncalibrated")

    def _summary(self):
        return super()._summary()+" · "+self._ranges()

    def _draw(self, p, area):
        for key, box in self._boxes().items():
            selected = self._selected == key
            if selected:
                p.setPen(pen("focus"))
                p.setBrush(ink("primary.subtle"))
                p.drawRoundedRect(box, T("radius.md"), T("radius.md"))
            role = "instrument.actual" if selected or not self._selected and key == "speed" else "text.primary"
            bound = self._config[self._axes[key]]
            value = self._value(key, trusted=True)
            text = self._format(key) if value is not None else self._text(self.quality(key))
            c, r = box.center(), min(box.width(), box.height())*.43
            divisions = 6 if key == "speed" else 4
            gauge(p, c, r, value, 0, bound, start=-126, sweep=252, count=divisions*4,
                  major=4, needle=True, role=role)
            for band in self._config["bands"].get(key, ()):
                start = -126+252*band["low"]/bound
                arc(p, c, r+3, start, 252*(band["high"]-band["low"])/bound,
                    band.get("role", "instrument.actual"), 4)
            if r >= 90:
                for i in range(divisions+1):
                    v = bound*i/divisions
                    pt = polar(c, r*.70, -126+i*252/divisions)
                    label(p, QRectF(pt.x()-21, pt.y()-9, 42, 18), f"{v:.3g}" if v%1 else f"{v:g}",
                          "text.secondary", "sm")
            label(p, QRectF(c.x()-r*.86, c.y()+r*.10, r*1.72, r*.37), text, role,
                  "title.md" if r > 92 else "md", weight="semibold")
            label(p, QRectF(c.x()-r*.80, c.y()+r*.48, r*1.6, r*.36), self._name(key), "text.secondary", "sm")
        footer = QRectF(6, area.bottom()-46, area.width()-12, 44)
        label(p, footer.adjusted(0, 0, 0, -23), self._format("engine"), weight="medium")
        label(p, footer.adjusted(0, 19, 0, 0), self._ranges(), "text.secondary", "sm")


class CylinderTemperatures(IndexedSelection, DataInstrument):
    """气缸编号固定两层温度柱的位置。缺测保留空位，峰值只标在指定温标。"""

    selection_changed = Signal(int, arguments=["cylinder"])
    _title = "A35"
    _fields = {"cyl": "int[]", "cht": "celsius[]", "egt": "celsius[]", "peaks": "celsius[]?"}
    _id_column = "cyl"
    _id_kind = "int"
    _defaults = {"cht_max": 250, "egt_max": 900, "peak_channel": "EGT"}
    _limits = {"cht_max": (.01, 1e7), "egt_max": (.01, 1e7)}
    _choices = {"peak_channel": ("EGT", "CHT")}
    _minimum = (258, 254)
    _preferred = (638, 308)

    def _identifiers(self):
        for key, index in sorted(super()._identifiers()):
            if 0 < key <= 2147483647:
                yield key, index

    def _configured(self, previous):
        self._accessible()

    def _text_value(self, key, field):
        value, state = self._at(key, field)
        if state == "valid":
            return self._cell(key, field)
        return self._text(state)+" "+origin(self, field, self._index[key])

    def _summary(self):
        if self._selected is None:
            return super()._summary()
        values = [self._name("cyl")+" "+str(self._selected)]
        for key in ("cht", "egt", "peaks"):
            title = self._name(key)+(" "+self._config["peak_channel"] if key == "peaks" else "")
            values.append(title+" "+self._text_value(self._selected, key))
        return " · ".join(values)

    def _layout(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        if area.width() > 446:
            details = area.adjusted(area.width()-158, 0, 0, 0)
            return area.adjusted(78, 0, -168, 0), details, True
        details = area.adjusted(0, area.height()-63, 0, 0)
        return area.adjusted(68, 0, 0, -68), details, False

    def _boxes(self):
        if not self._index:
            return {}
        plot, _, _ = self._layout()
        names = tuple(self._index)
        count = min(len(names), max(1, int(plot.width()/max(41, self._hit_size()))))
        first = min(max(names.index(self._selected)-count//2, 0), len(names)-count)
        w = plot.width()/count
        return {key: QRectF(plot.x()+i*w, plot.top(), w, plot.height())
                for i, key in enumerate(names[first:first+count])}

    def mousePressEvent(self, event):
        plot, _, _ = self._layout()
        if (event.button() == Qt.LeftButton and event.position().x() < plot.left()
                and plot.bottom()-30 <= event.position().y() <= plot.bottom()
                and len(self._boxes()) < len(self._index)):
            self._step(-1 if event.position().x() < plot.left()/2 else 1)
            return
        if plot.contains(event.position()):
            super().mousePressEvent(event)

    def wheelEvent(self, event):
        amount = event.angleDelta().x() or event.angleDelta().y()
        if self.hasFocus() and len(self._boxes()) < len(self._index) and amount:
            self._step(-1 if amount > 0 else 1)
            event.accept()
            return
        super().wheelEvent(event)

    def _draw(self, p, area):
        boxes = self._boxes()
        if not boxes:
            super()._draw(p, area)
            return
        plot, details, wide = self._layout()
        p.setBrush(ink("primary.subtle"))
        p.setPen(pen("focus"))
        p.drawRoundedRect(boxes[self._selected].adjusted(2, 1, -2, -1), T("radius.sm"), T("radius.sm"))
        visible = len(boxes) < len(self._index)
        step = (plot.height()-30)/2
        for i, field in enumerate(("cht", "egt")):
            limit = self._config[field+"_max"]
            top = plot.y()+i*step+10
            bottom = plot.y()+(i+1)*step-10
            label(p, QRectF(3, top-9, plot.x()-10, 18), f"{limit:g}", "text.secondary", "sm")
            label(p, QRectF(3, bottom-9, plot.x()-10, 18), "0", "text.secondary", "sm")
            label(p, QRectF(3, (top+bottom)/2-12, plot.x()-10, 24), self._name(field), "text.secondary", "sm")
            for y in (top, bottom):
                p.setPen(pen("border.strong", dashed=y == top))
                p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            for key, box in boxes.items():
                x, bar_width = box.center().x(), min(46., box.width()*.52)
                value, state = self._at(key, field)
                if state == "valid":
                    h = max(0., min(1., value/limit))*(bottom-top)
                    role = "instrument.actual" if key == self._selected else (
                        "instrument.selected" if i == 0 else "text.secondary")
                    p.fillRect(QRectF(x-bar_width/2, bottom-h, bar_width, h), ink(role))
                    if value < 0 or value > limit:
                        marker(p, QPointF(x, bottom if value < 0 else top), 180 if value < 0 else 0, 0, 4)
                else:
                    label(p, QRectF(box.x(), (top+bottom)/2-12, box.width(), 24),
                          self._text(state), "text.secondary", "sm")
                peak, quality = self._at(key, "peaks")
                if self._config["peak_channel"] == field.upper() and quality == "valid" and 0 <= peak <= limit:
                    y = bottom-(bottom-top)*peak/limit
                    p.setPen(pen("instrument.draft", 3))
                    p.drawLine(QPointF(x-bar_width*.65, y), QPointF(x+bar_width*.65, y))
        for key, box in boxes.items():
            label(p, box.adjusted(0, box.height()-30, 0, 0), str(key),
                  "instrument.actual" if key == self._selected else "text.primary", weight="medium")
        if visible:
            index = tuple(self._index).index(self._selected)+1
            label(p, QRectF(0, plot.bottom()-30, plot.x()-3, 30), f"‹ {index}/{len(self._index)} ›",
                  "text.secondary", "sm")
        header = self._name("cyl")+" "+str(self._selected)
        if wide:
            label(p, details.adjusted(0, 0, 0, 36-details.height()), header, "instrument.actual",
                  "title.sm", weight="semibold")
            details = details.adjusted(0, 36, 0, 0)
        for i, field in enumerate(("cht", "egt", "peaks")):
            if wide:
                h = details.height()/3
                cell = QRectF(details.x(), details.y()+i*h, details.width(), h)
            else:
                w = details.width()/3
                cell = QRectF(details.x()+i*w, details.y(), w, details.height())
            title = self._name(field)
            if field == "peaks":
                title += " "+self._config["peak_channel"]
            label(p, cell.adjusted(1, 0, -1, -cell.height()*.54), title, "text.secondary", "sm")
            label(p, cell.adjusted(1, cell.height()*.39, -1, 0), self._text_value(self._selected, field),
                  "instrument.draft" if i == 2 else "text.primary", "title.sm" if wide else "sm", weight="medium")


class RotorTachometer(AxisSelection, DataInstrument):
    """同一百分比刻度下的旋翼长实针和发动机短空心针，分别按独立参考值换算。"""

    selection_changed = Signal(str, arguments=["rotor"])
    _title = "A46"
    _fields = {"nr": "rpm", "ne": "rpm", "ref_nr": "rpm", "ref_ne": "rpm"}
    _defaults = {"percent_scale": (60, 120), "show_raw": True}
    _axes = ("nr", "ne")
    _footer = 52
    _minimum = (222, 200)
    _preferred = (578, 288)

    def _validate_config(self, options):
        if not interval(options["percent_scale"], positive=True):
            raise ValueError("百分比刻度必须非负且递增")

    def _percent(self, key):
        actual, ref = (self._value(k, trusted=True) for k in (key, "ref_"+key))
        if actual is None or actual < 0 or ref is None or ref <= 0:
            return None
        percent = actual/ref*100
        return percent if finite(percent) else None

    def _percent_text(self, key):
        value = self._percent(key)
        if value is None:
            for field in (key, "ref_"+key):
                if self.quality(field) != "valid":
                    return self._text(self.quality(field))
            return self._text("invalid")
        low, high = self._config["percent_scale"]
        flag = "↑ " if value > high else "↓ " if value < low else ""
        return f"{flag}{value:.1f}"+self._text("unit.%", "%")

    def _spread(self):
        a, b = (self._percent(k) for k in self._axes)
        if a is None or b is None:
            return self._text("blank")
        return f"{a-b:+.1f} "+self._text("rpm_points")

    def _summary(self):
        k = self._selected
        return " · ".join((self._name(k), self._percent_text(k), self._describe(k), self._describe("ref_"+k),
                           self._text("rpm_spread"), self._spread()))

    def _rows(self):
        rows = super()._rows()
        if self.width() >= 448:
            for box in rows.values():
                box.setLeft(self.width()*.53)
        return rows

    def _draw(self, p, area):
        low, high = self._config["percent_scale"]
        rows = self._rows()
        if self.width() >= 448:
            center = QPointF(area.width()*.262, area.center().y())
            r = min(area.width()*.246, area.height()*.46)
            p.setPen(pen("instrument.grid", 1.4))
            p.setBrush(ink("bg.muted"))
            p.drawEllipse(disc(center, r))
            ticks(p, center, r-6, -124, 248, 30, length=13)
            for i in range(7):
                pos = polar(center, r*.71, -124+i*248/6)
                label(p, disc(pos, 21), f"{low+(high-low)*i/6:g}", scale="sm", weight="medium")
            label(p, disc(center+QPointF(0, r*.54), 28), self._text("unit.%", "%"), "text.secondary")
            for key in self._axes:
                pct = self._percent(key)
                if pct is None:
                    continue
                angle = -124+248*min(1, max(0, (pct-low)/(high-low)))
                if key == "nr":
                    p.setPen(pen("instrument.actual", 5 if key == self._selected else 3))
                    p.drawLine(polar(center, -10, angle), polar(center, r*.91, angle))
                else:
                    p.setBrush(Qt.NoBrush)
                    p.setPen(pen("instrument.draft", 3 if key == self._selected else 2))
                    p.drawPolygon(QPolygonF([polar(center, 9, angle-90), polar(center, r*.60, angle),
                                            polar(center, 9, angle+90)]))
            p.setPen(pen("bg.base", 2))
            p.setBrush(ink("text.primary"))
            p.drawEllipse(disc(center, 6))
        for k, box in rows.items():
            selected = k == self._selected
            role = "instrument.actual" if k == "nr" else "instrument.draft"
            if selected:
                p.fillRect(box.adjusted(0, 2, 0, -2), ink("primary.subtle"))
            x, y = box.left()+8, box.center().y()
            label(p, QRectF(x, y-33, box.width()-16, 24), self._name(k), "text.secondary", "sm",
                  align=Qt.AlignLeft, weight="semibold" if selected else "regular")
            width = box.width()-16
            frac = .5 if self._config["show_raw"] else 1
            label(p, QRectF(x, y-10, width*frac, 36), self._percent_text(k), role,
                  "title.lg" if width > 237 else "title.sm", weight="semibold", align=Qt.AlignLeft)
            if self._config["show_raw"]:
                label(p, QRectF(x+width*.5, y-10, width*.5, 36), self._format(k), align=Qt.AlignRight)
        foot = QRectF(rows["nr"].x(), area.bottom()-52, rows["nr"].width(), 24)
        label(p, foot, self._text("rpm_spread")+"   "+self._spread(), weight="medium")
        ref = "ref_"+self._selected
        label(p, foot.translated(0, 22), self._name(ref)+"   "+self._format(ref), "text.secondary", "sm")


class RotorControlPositions(AxisSelection, PanelInstrument):
    """机体坐标的周期变距输入与行程。鼠标只移动查看焦点。"""

    selection_changed = Signal(str, arguments=["axis"])
    _title = "A47"
    _fields = {"collective": "pct", "lateral": "pct", "forward": "pct", "pedals": "pct"}
    _defaults = {"neutral": (0, 0, 0), "positive": "right_forward"}
    _choices = {"positive": ("right_forward", "left_forward", "right_aft", "left_aft")}
    _axes = ("lateral", "forward", "collective", "pedals")
    _minimum = (246, 308)
    _preferred = (640, 316)

    def _validate_config(self, options):
        values = options["neutral"]
        if not isinstance(values, tuple) or len(values) != 3 or not all(finite(x) and abs(x) <= 100 for x in values):
            raise ValueError("中立点按横向、纵向、脚蹬顺序提供三个行程百分比")

    def _sign(self, key):
        positive = self._config["positive"]
        if key == "collective":
            return 1
        normal = "forward" if key == "forward" else "right"
        return 1 if normal in positive else -1

    def _neutral(self, key):
        if key == "collective":
            return 0
        i = ("lateral", "forward", "pedals").index(key)
        return self._config["neutral"][i]*self._sign(key)

    def _position(self, key):
        value = self._value(key, trusted=True)
        low = 0 if key == "collective" else -100
        return value*self._sign(key) if value is not None and low <= value <= 100 else None

    def _number(self, key):
        value = self._position(key)
        if value is None:
            return self._text(self.quality(key) if self.quality(key) != "valid" else "invalid")
        unit = self._text("unit.%", "%")
        if key == "collective" or value == 0:
            return f"{value:g}"+unit
        if key == "forward":
            direction = "cyclic_front" if value > 0 else "cyclic_aft"
        else:
            direction = "right" if value > 0 else "left"
        return self._text(direction)+f" {abs(value):g}"+unit

    def _note(self):
        return "   ·   ".join((self._name(self._selected), self._text("cyclic_neutral")+" "+
                                f"{self._neutral(self._selected):g}"+self._text("unit.%", "%")))

    def _summary(self):
        return " · ".join((self._note(), self._number(self._selected), super()._summary()))

    def _layout(self):
        g = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(g, g, -g, -g)
        if self.width() >= 468:
            face = area.adjusted(0, 0, -area.width()*.52, 0)
            read = area.adjusted(face.width()+g, 0, 0, -28)
        else:
            face = area.adjusted(0, 0, 0, -154)
            read = area.adjusted(0, face.height(), 0, -26)
        content = min(face.width()-58, face.height()-40)
        return disc(face.center(), max(8, content/2)), read

    def _rows(self):
        box = self._layout()[1]
        h = min(box.height()*.38, 94)
        w = box.width()/2
        return {k: QRectF(box.x()+i%2*w, box.top()+(h if i >= 2 else 0),
                          w, h if i < 2 else box.height()-h) for i, k in enumerate(self._axes)}

    def _cyclic(self, neutral=False):
        x, y = ((self._neutral if neutral else self._position)(k) for k in ("lateral", "forward"))
        if x is not None and y is not None:
            square = self._layout()[0]
            return square.center()+QPointF(x, -y)*(square.width()/200)

    def _draw(self, p, area):
        square, read = self._layout()
        c, r = square.center(), square.width()/2
        p.fillRect(square, ink("bg.muted"))
        p.setPen(pen("instrument.grid"))
        p.setBrush(Qt.NoBrush)
        p.drawRect(square)
        for s in (.5, 1):
            p.drawEllipse(disc(c, r*s))
        for i in (-.5, 0, .5):
            for k, d in (("lateral", QPointF(r, 0)), ("forward", QPointF(0, r))):
                p.setPen(pen("text.secondary" if i == 0 else "instrument.grid",
                             2 if i == 0 and k == self._selected else 1))
                axis = c+QPointF(d.y(), d.x())*i
                p.drawLine(axis-d, axis+d)
        for side, angle in (("cyclic_front", 0), ("right", 90), ("cyclic_aft", 180), ("left", 270)):
            label(p, disc(polar(c, r+13, angle), 18), self._text(side), scale="sm")
        p.setPen(pen("instrument.draft", 2))
        p.drawRect(disc(self._cyclic(True), 5))
        pt = self._cyclic()
        if pt is not None:
            p.setPen(pen("instrument.actual", 1, True))
            p.drawLine(pt, QPointF(pt.x(), c.y()))
            p.drawLine(pt, QPointF(c.x(), pt.y()))
            p.setBrush(ink("instrument.actual"))
            p.setPen(pen("bg.base", 2))
            p.drawEllipse(disc(pt, 7))
        for key, row in self._rows().items():
            selected = self._selected == key
            if selected:
                p.fillRect(row.adjusted(2, 0, -2, 0), ink("primary.subtle"))
            height = min(28, row.height()*.46)
            value = self._position(key)
            title = QRectF(row.x()+4, row.y(), row.width()-8, height)
            if key == "collective":
                title.setWidth(title.width()-26)
            label(p, title, self._name(key), "text.secondary", "sm")
            label(p, title.translated(0, height), self._number(key),
                  "instrument.actual" if selected else "text.primary", "title.sm" if height >= 24 else "md",
                  weight="semibold" if selected else "medium")
            if key == "collective":
                bar = QRectF(row.right()-22, row.top()+8, 6, row.height()-16)
                p.fillRect(bar, ink("border.strong"))
                if value is not None:
                    y = bar.bottom()-bar.height()*value/100
                    p.fillRect(QRectF(bar.left(), y, bar.width(), bar.bottom()-y), ink("instrument.actual"))
                    marker(p, QPointF(bar.left()-2, y), 270, 0, 6, role="text.primary")
            elif key == "pedals":
                bar = QRectF(row.x()+10, row.y()+row.height()*.81, row.width()-20, 6)
                rail(p, bar, value, -100, 100, limit=self._neutral(key))
        note = QRectF(read.x(), read.bottom(), read.width(), 27)
        label(p, note, self._note(), "text.secondary", "sm")


class DroneLinkStatus(IndexedSelection, DataInstrument):
    """按方向独立显示心跳、丢包率和信号。只有明确提供了单位才标出信号计量单位。"""

    selection_changed = Signal(str, arguments=["direction"])
    _title = "A48"
    _fields = {"directions": "str[]", "age": "ms[]", "loss": "pct[]", "rssi": "float[]", "unit": "str", "window": "s"}
    _defaults = {"signal_scale": (-110, -40), "show_age": True}
    _id_column = "directions"
    _preferred = (652, 301)
    _minimum = (228, 226)

    def _validate_config(self, options):
        if not interval(options["signal_scale"]):
            raise ValueError("信号量程需要递增上下限")

    def _name_for(self, key):
        if key in ("UP", "DOWN"):
            return self._text("drone_uplink" if key == "UP" else "drone_downlink")
        return key

    def _strength(self, key):
        value, state = self._at(key, "rssi")
        if state != "valid":
            return None, self._text(state)
        unit = self._value("unit", trusted=True)
        if not unit:
            return None, f"{value:g} · "+self._text("uncalibrated")
        values = self._value("rssi")
        declared = getattr(values[self._index[key]], "unit", "") or self._channels.readings["rssi"].unit
        if declared and declared != unit:
            return None, self._text("invalid")
        return value, f"{value:g} "+unit

    def _loss(self, key):
        value, state = self._at(key, "loss")
        if state != "valid" or not 0 <= value <= 100:
            return self._text(state if state != "valid" else "invalid")
        return self._cell(key, "loss")

    def _connected(self, key):
        age, quality = self._at(key, "age")
        loss, status = self._at(key, "loss")
        return quality == "valid" and age >= 0 and not (status == "valid" and loss == 100)

    def _age_text(self, key):
        if not self._connected(key):
            age, quality = self._at(key, "age")
            loss, status = self._at(key, "loss")
            if status == "valid" and loss == 100 or quality == "stale":
                return self._text("device_lost")
            return self._text(quality if quality != "valid" else "invalid")
        return self._cell(key, "age") if self._config["show_age"] else self._text("device_link")

    def _window(self):
        value = self._value("window", trusted=True)
        return self._format("window") if value is not None and value > 0 else self._text("unknown")

    def _summary(self):
        key = self._selected
        if not key:
            return super()._summary()
        return " · ".join((self._name_for(key), self._age_text(key), self._name("loss")+" "+self._loss(key),
                           self._strength(key)[1], self._name("window")+" "+self._window()))

    def _arrows(self):
        if self.width() < 462 or self.height() < 248:
            return {}
        h = min(92, self.height()*.29)
        return {k: QRectF(108, 4+i*h/2, self.width()-216, h/2)
                for i, k in enumerate(("UP", "DOWN")) if k in self._index}

    def _boxes(self):
        if not self._index:
            return {}
        g = T("layout.inline.gap")
        top = min(92, self.height()*.29)+40 if self._arrows() else g
        area = QRectF(self.rect()).adjusted(g, top, -g, -38)
        keys = tuple(self._index)
        count = max(1, min(len(keys), int(area.height()/(48 if self._arrows() else 68))))
        start = min(len(keys)-count, keys.index(self._selected)//count*count)
        step = min(90, area.height()/count)
        return {k: QRectF(g, area.y()+i*step, area.width(), step) for i, k in enumerate(keys[start:start+count])}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for k, box in self._arrows().items():
                if box.contains(event.position()):
                    self.set_selected_id(k)
                    return
        super().mousePressEvent(event)

    def _diagram(self, p, arrows):
        y = min(92, self.height()*.29)/2+4
        ground = QPointF(58, y-6)
        p.setPen(pen("text.primary", 2))
        p.setBrush(ink("text.primary"))
        p.drawEllipse(disc(ground, 4))
        for sign in (-1, 1):
            p.drawLine(ground, ground+QPointF(sign*13, 33))
            for r in (14, 23):
                arc(p, ground, r, sign*90-36, 72, "text.primary", 2)
        center = QPointF(self.width()-58, y)
        p.setPen(pen("text.primary", 2))
        p.setBrush(ink("bg.muted"))
        for dx in (-20, 20):
            for dy in (-15, 15):
                end = center+QPointF(dx, dy)
                p.drawLine(center, end)
                p.drawEllipse(disc(end, 9))
        p.setBrush(ink("text.primary"))
        p.drawRoundedRect(disc(center, 8), 3, 3)
        for key, rect in arrows.items():
            up = key == "UP"
            a, b = QPointF(rect.x(), rect.center().y()), QPointF(rect.right(), rect.center().y())
            ok = self._connected(key)
            role = ("instrument.actual" if key == self._selected else "primary") if ok else "text.secondary"
            p.setPen(pen(role, 3 if key == self._selected else 2, dashed=not ok))
            p.drawLine(a, b)
            if ok:
                marker(p, b if up else a, 270 if up else 90, 0, 8, role=role)
            else:
                p.fillRect(disc(rect.center(), 12), ink("bg.base"))
                label(p, disc(rect.center(), 15), "×", "warning", "title.md", weight="semibold")
        width = self.width()-16
        for start, length, name in ((0, .19, "directions"), (.19, .23, "age"),
                                    (.42, .19, "loss"), (.61, .39, "rssi")):
            title = self._name(name) if name != "age" or self._config["show_age"] else self._text("link_state")
            label(p, QRectF(8+width*start, 2*y, width*length, 30), title, "text.secondary", "sm")

    def _draw(self, p, area):
        if not self._index:
            return super()._draw(p, area)
        arrows = self._arrows()
        if arrows:
            self._diagram(p, arrows)
        for key, box in self._boxes().items():
            selected = key == self._selected
            if selected:
                p.fillRect(box.adjusted(0, 2, 0, -2), ink("primary.subtle"))
            role = "instrument.actual" if selected else "text.primary"
            x, y, w, h = box.getRect()
            line = h if arrows else h/2
            label(p, QRectF(x, y, w*(.19 if arrows else .32), line),
                  self._name_for(key), role, weight="semibold")
            age_box = QRectF(x+w*.19, y, w*.23, h) if arrows else QRectF(x+w*.32, y, w*.68, line)
            label(p, age_box, self._age_text(key),
                  "text.primary" if self._connected(key) else "warning", weight="medium")
            loss_box = QRectF(x+w*.42, y, w*.19, h) if arrows else QRectF(x, y+line, w*.36, line)
            label(p, loss_box, self._loss(key))
            value, text = self._strength(key)
            sx = x+w*(.62 if arrows else .36)
            mid = y+h*(.5 if arrows else .75)
            if value is not None and self._connected(key):
                lo, hi = self._config["signal_scale"]
                bars = round(5*max(0, min(1, (value-lo)/(hi-lo))))
                for i in range(5):
                    height = 4+i*4
                    p.fillRect(QRectF(sx+8*i, mid+10-height, 5, height),
                               ink(role if i < bars else "border.strong"))
                sx += 42
            label(p, QRectF(sx, mid-line/2, box.right()-sx-4, line), text, role, weight="medium")
        label(p, QRectF(4, area.bottom()-38, area.width()-8, 34),
              self._summary() if len(self._index) == 1 else
              "   ·   ".join((self._name_for(self._selected), self._strength(self._selected)[1],
                              self._name("window")+" "+self._window())), "text.secondary", "sm")


class HomeVector(DataInstrument):
    """纯只读返航点向量。方位、水平距离与相对高度来自同一位置快照。"""

    details_changed = Signal(bool, arguments=["expanded"])
    _title = "A49"
    _fields = {"home_id": "str?", "distance": "m?", "bearing": "deg?", "relative_alt": "m?", "reference": "str"}
    _defaults = {"orientation": "north_up", "range_m": 1000}
    _limits = {"range_m": (.01, 1.e9)}
    _choices = {"orientation": ("north_up", "reference_up")}
    _preferred = (594, 308)
    _minimum = (228, 218)

    def __init__(self, parent=None, *, clock=None):
        self._expanded = False
        self._home_key = None
        super().__init__(parent, clock=clock)

    def _home(self):
        return self._value("home_id", trusted=True)

    def _changed(self, previous):
        home = self._home()
        packet = self.data()
        key = (home, packet.meta.source, packet.meta.session) if home else None
        if key != self._home_key:
            self._home_key = key
            self.set_expanded(False)
        self._accessible()

    def set_expanded(self, expanded: bool) -> None:
        """显示或收起当前返航点的标识与基准，不改变距离和高度。"""
        self._check_thread()
        state = bool(expanded and self._home())
        if state != self._expanded:
            self._expanded = state
            self._accessible()
            self.update()
            self.details_changed.emit(state)

    def is_expanded(self) -> bool:
        """是否正在查看基准说明。"""
        return self._expanded

    def _reference(self):
        raw = self._value("reference", trusted=True)
        if raw in ("T", "M") and (raw == "T" or self._config["orientation"] == "reference_up"):
            return raw

    def _bearing(self):
        ref = self._reference()
        own = self._channels.readings["bearing"].reference
        angle = self._value("bearing", trusted=True)
        if self._home() and ref and angle is not None and (not own or own == ref):
            return angle % 360

    def _distance(self):
        value = self._value("distance", trusted=True)
        return value if self._home() and value is not None and value >= 0 else None

    def _caption(self):
        if not self._home():
            return self._text("home_none")
        alt_ref = self._channels.readings["relative_alt"].reference or self._home()
        return "   ·   ".join((self._home(), self._name("reference")+" "+self._format("reference"),
                               self._text("home_datum")+" "+alt_ref))

    def _reading(self, key):
        if not self._home():
            return self._text("blank")
        if self.quality(key) != "valid":
            return self._text(self.quality(key))
        if key == "bearing":
            angle = self._bearing()
            return (f"{round(angle)%360:03d}"+self._unit(key)+" "+self._reference()
                    if angle is not None else self._text("ref_mismatch"))
        if key == "distance":
            d = self._distance()
            if d is None:
                return self._text("invalid")
            return ("↑ " if d > self._config["range_m"] else "")+self._format(key)
        ref = self._channels.readings["relative_alt"].reference
        if ref and ref != self._home():
            return self._text("ref_mismatch")
        return f"{self._value(key):+g} "+self._unit(key)

    def _summary(self):
        if not self._home():
            return self._text("home_none")
        return " · ".join((self._caption(), *(self._name(k)+" "+self._reading(k)
                           for k in ("bearing", "distance", "relative_alt"))))

    def _layout(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -36)
        compact = area.width() < 380
        w = min(area.width()*.37, 116) if compact else area.width()*.55
        face = QRectF(area.x(), area.y(), w, area.height())
        r = max(10, min(w, area.height())/2-(7 if compact else 24))
        return face.center(), r, area.adjusted(w+gap, 0, 0, 0), compact

    def _symbol(self):
        distance, angle = self._distance(), self._bearing()
        c, r, _, compact = self._layout()
        if distance == 0:
            return c
        if distance is not None and angle is not None:
            return polar(c, min(1, distance/self._config["range_m"])*(r-8), angle)

    def mousePressEvent(self, event):
        pos = self._symbol()
        if (event.button() == Qt.LeftButton and pos is not None
                and (pos-event.position()).manhattanLength() <= self._hit_size()*.8):
            self.set_expanded(not self._expanded)
            return
        super().mousePressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() != Qt.MouseFocusReason:
            self.set_expanded(True)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Enter, Qt.Key_Return, Qt.Key_Space):
            if not event.isAutoRepeat():
                self.set_expanded(not self._expanded)
        elif event.key() == Qt.Key_Escape:
            self.set_expanded(False)
        else:
            super().keyPressEvent(event)

    def _draw(self, p, area):
        if not self._home():
            label(p, area, self._text("home_none"), "text.secondary")
            return
        c, r, values, compact = self._layout()
        p.setPen(pen("instrument.grid", 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(disc(c, r))
        if not compact:
            p.drawEllipse(disc(c, r*.5))
            ticks(p, c, r, 0, 360, 12, 3, length=11)
            for i, side in enumerate(("north", "east", "south", "west")):
                label(p, disc(polar(c, r+12, i*90), 16), self._text(side), "text.secondary", "sm")
        p.setBrush(ink("text.primary"))
        p.drawEllipse(disc(c, 4))
        home = self._symbol()
        if home is not None:
            p.setPen(pen("instrument.actual", 2))
            p.drawLine(c, home)
            if compact and self._bearing() is not None and self._distance() > 0:
                marker(p, home, self._bearing()+180, 0, 7, role="instrument.actual")
            else:
                p.setBrush(ink("instrument.actual"))
                p.drawPolygon(QPolygonF([home+QPointF(x, y) for x, y in
                                         ((-10, -1), (0, -10), (10, -1), (7, -1), (7, 8),
                                          (2, 8), (2, 1), (-2, 1), (-2, 8), (-7, 8), (-7, -1))]))
        for i, key in enumerate(("bearing", "distance", "relative_alt")):
            h = values.height()/3
            label(p, QRectF(values.x(), values.y()+h*i, values.width(), h*.42),
                  self._name(key), "text.secondary", "sm", align=Qt.AlignLeft)
            label(p, QRectF(values.x(), values.y()+h*(i+.42), values.width(), h*.58),
                  self._reading(key), "instrument.actual" if i == 0 else "text.primary",
                  "title.sm" if compact or h < 68 else "title.lg", weight="semibold", align=Qt.AlignLeft)
        info = "   ·   ".join((self._home(), self._text("range")+f" {self._config['range_m']:g} "
                               +self._unit("distance")))
        label(p, QRectF(6, area.bottom()-34, area.width()-12, 30), self._caption() if self._expanded else info,
              "text.secondary", "sm")


class EnergyVariometer(DataInstrument):
    """接入已补偿升降率与外部均值。切换模式、窗口或来源后等待同一时基的新窗口。"""

    _title = "A50"
    _fields = {"rate": "m_s", "mode": "str", "average": "m_s?", "window": "s"}
    _defaults = {"span": 5, "tick": 1, "show_average": True}
    _limits = {"span": (.01, 1e5), "tick": (.001, 1e5)}
    _preferred = (540, 308)
    _minimum = (222, 212)

    def __init__(self, parent=None, *, clock=None):
        self._context = self._window_start = None
        self._waiting = False
        self._inspect = False
        super().__init__(parent, clock=clock)

    def _validate_config(self, candidate):
        if not 1 <= candidate["span"]/candidate["tick"] <= 100:
            raise ValueError("每侧需要 1 至 100 个分度")

    def _changed(self, previous):
        if self.data() is None:
            self._context = self._window_start = None
            self._waiting = self._inspect = False
            return
        meta = self.data().meta
        rate = self._channels.readings["rate"]
        window = self._value("window", trusted=True)
        mode = self._value("mode", trusted=True)
        average = self._channels.readings["average"]
        stamp = meta.sampled_at or rate.sampled_at
        now = stamp if stamp is not None else self._now()
        context = (meta.source, meta.session, meta.channel, rate.source, rate.session, rate.channel,
                   rate.reference, average.source, average.session, mode, window, stamp is not None)
        valid = (mode and window is not None and window > 0 and self.quality("rate") == "valid"
                 and (not rate.reference or rate.reference == mode))
        if not valid or (self._context is not None and self._context != context):
            self._waiting = True
            self._window_start = now if valid else None
        elif self._waiting and previous is not self.data():
            if self._window_start is None or now < self._window_start:
                self._window_start = now
            duration = now-self._window_start
            elapsed = duration.total_seconds() if stamp is not None else duration
            ready = elapsed >= window
            if stamp is not None and average.sampled_at is not None:
                ready = ready and (average.sampled_at-self._window_start).total_seconds() >= window
            if ready and self.quality("average") == "valid":
                self._waiting = False
        self._context = context
        self._accessible()

    def _sample(self, key):
        mode = self._value("mode", trusted=True)
        if not mode or key == "average" and self._waiting:
            return None
        ref = self._channels.readings[key].reference
        if ref and ref != mode:
            return None
        return self._value(key, trusted=True)

    def _display(self, key):
        if not self._value("mode", trusted=True):
            return self._text("mode_unavailable")
        if key == "average" and self._waiting:
            return self._text("average_pending")
        value = self._sample(key)
        if value is None:
            return self._text(self.quality(key) if self.quality(key) != "valid" else "ref_mismatch")
        span = self._config["span"]
        flag = "↑ " if value > span else "↓ " if value < -span else ""
        return f"{flag}{value:+g} "+self._unit(key)

    def _summary(self):
        parts = [self._format("mode"), self._name("rate")+" "+self._display("rate")]
        if self._config["show_average"]:
            parts.extend((self._name("average")+" "+self._display("average"), self._describe("window")))
        return " · ".join(parts)

    def _rows(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        if self.width() >= 392:
            area.setLeft(self.width()*.52)
        keys = ("mode", "rate", "average") if self._config["show_average"] else ("mode", "rate")
        h = area.height()/len(keys)
        return {k: QRectF(area.x(), area.y()+i*h, area.width(), h) for i, k in enumerate(keys)}

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() != Qt.MouseFocusReason:
            self._inspect = True

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._rows().get("average", QRectF()).contains(event.position()):
            self._inspect = not self._inspect
            self.update()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_Escape):
            self._inspect = event.key() != Qt.Key_Escape and not self._inspect
            self.update()
        else:
            super().keyPressEvent(event)

    def _draw(self, p, area):
        span, tick = self._config["span"], self._config["tick"]
        if self.width() >= 392:
            c = QPointF(area.width()*.39, area.center().y())
            r = min(area.width()*.33, area.height()*.44)
            arc(p, c, r, -164, 148, "instrument.grid", 4)
            n = int(span/tick)
            stride = max(1, int(n/max(1, r/23)+.999))
            for i in range(-n, n+1):
                angle = -90+74*i*tick/span
                p.setPen(pen("text.secondary", 1.5))
                p.drawLine(polar(c, r-10, angle), polar(c, r+2, angle))
                if not i % stride:
                    label(p, disc(polar(c, r-28, angle), 22), f"{i*tick:+g}" if i else "0",
                          scale="sm", weight="medium")
            for key in ("rate", "average"):
                value = self._sample(key)
                if value is None or key == "average" and not self._config["show_average"]:
                    continue
                angle = -90+74*max(-1, min(1, value/span))
                if key == "average":
                    marker(p, c, angle, r-7, 7, hollow=True)
                else:
                    arc(p, c, r, -90, angle+90, "instrument.actual", 5)
                    p.setPen(pen("instrument.actual", 2))
                    p.drawLine(c, polar(c, r-12, angle))
            p.setPen(pen("bg.base", 1.5))
            p.setBrush(ink("text.primary"))
            p.drawEllipse(disc(c, 6))
        for key, box in self._rows().items():
            title = self._name(key)
            if key == "average" and self._inspect:
                title += "   ·   "+self._format("window")
                p.fillRect(box.adjusted(0, 2, -2, -2), ink("primary.subtle"))
            role = {"rate": "instrument.actual", "average": "instrument.selected"}.get(key, "text.primary")
            text = self._format("mode") if key == "mode" else self._display(key)
            label(p, box.adjusted(8, 0, -4, -box.height()*.56), title, "text.secondary", "sm", align=Qt.AlignLeft)
            label(p, box.adjusted(8, box.height()*.41, -4, -2), text, role,
                  "title.lg" if box.height() > 78 else "title.sm", weight="semibold", align=Qt.AlignLeft)
