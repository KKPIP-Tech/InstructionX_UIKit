# -*- coding: utf-8 -*-
"""可旋转罗盘。数据读数立即更新，连续且同源的卡面沿短弧转动。"""

from __future__ import annotations

from math import gcd
from time import monotonic

from PySide6.QtCore import QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QPolygonF

from ..theme import T
from .base import DataInstrument
from .drawing import arc, clipped, delta, disc, ink, label, marker, pen, polar, ticks
from .readouts import readout, split


class Compass(DataInstrument):
    """读取两个带独立北向基准的量。任何不兼容的基准都不能叠加。"""

    _second = "selected_heading"
    _references = ("reference", "reference")
    _marine = False

    def __init__(self, parent=None, *, clock=None):
        self._display = self._source = self._target = None
        self._hover = self._reduced = False
        self._stream_until = 0.
        self._rim_geometry = self._rim_boxes = None
        self._inspect = None
        super().__init__(parent, clock=clock)
        self._turn = QVariantAnimation(self)
        self._turn.valueChanged.connect(self._rotate)

    def set_reduced_motion(self, reduced: bool) -> None:
        """关闭卡面插值并立即显示当前角度。跳转和离线检查可使用此选项。"""
        self._reduced = bool(reduced)
        if reduced:
            self._snap()

    def _snap(self, *, publish=False):
        self._stream_until = 0.
        self._turn.stop()
        self._display = self._target
        if not publish:
            self._update_data()

    def _suspend(self):
        super()._suspend()
        self._snap()

    def on_ui_deactivated(self):
        super().on_ui_deactivated()
        self._snap()

    def _rotate(self, value):
        self._display = float(value) % 360
        self._update_data()

    def _ref(self, field):
        key = self._references[int(field == self._second)]
        supplied = self._channels.readings[field].reference
        frame = self._value(key, trusted=True)
        if supplied and frame and supplied != frame:
            return ""
        return supplied or frame or ""

    def _changed(self, previous):
        value = self._value("heading", trusted=True)
        target = value % 360 if value is not None else None
        reading = self._channels.readings["heading"]
        source = (reading.source, reading.channel, reading.session, self._ref("heading"))
        if (source, target) == (self._source, self._target):
            return
        prior, self._source = self._source, source
        self._target = target
        if (not self._running() or self._reduced or self._display is None or target is None
                or prior != source or not source[-1] or not T("duration.fast")):
            self._snap(publish=True)
            return
        # 短弧未走完就收到新角度时改为跟随输入。反复重启动画会让盘面留在旧航向。
        now = monotonic()
        duration = T("duration.fast")
        if self._turn.state() == QVariantAnimation.Running or now < self._stream_until:
            self._snap(publish=True)
            self._stream_until = now + duration / 1000
            return
        start = self._display
        self._turn.setDuration(duration)
        self._turn.setStartValue(float(start))
        self._turn.setEndValue(float(start + delta(target, start)))
        self._turn.start()

    def angle_difference(self) -> float | None:
        """取得目标或航迹相对当前航向的有向短弧角，缺同一基准时返回 None。"""
        heading = self._value("heading", trusted=True)
        other = self._value(self._second, trusted=True)
        reference = self._ref("heading")
        if heading is None or other is None or not reference or reference != self._ref(self._second):
            return None
        return delta(other, heading)

    def _gap_text(self):
        gap = self.angle_difference()
        if gap is None:
            if self._value("heading") is not None and self._value(self._second) is not None:
                if self._ref("heading") != self._ref(self._second):
                    return self._text("ref_mismatch")
            return ""
        direction = self._text("right" if gap > 0 else "left") if gap else ""
        return f"{direction} {abs(gap):g}{self._unit('heading')}".strip()

    def _format(self, field):
        value = self._value(field)
        if field not in ("heading", self._second) or value is None:
            return super()._format(field)
        digits = self._config.get("pad_digits", 3)
        ref = self._ref(field) or self._text("blank")
        return f"{round(value) % 360:0{digits}d}{self._unit(field)} {ref}"

    def _summary(self):
        return " · ".join(filter(None, (self._describe("heading"), self._describe(self._second),
                                        self._gap_text())))

    def _layout(self):
        pad = T("layout.inset.pad_x")
        region = QRectF(self.rect()).adjusted(pad, pad, -pad, -pad)
        face, cells, wide = split(region, 2, side=174)
        if wide and face.height() >= 180:
            step = min(88.0, face.height() / 3)
            cells = [QRectF(cells[0].left(), region.center().y() + (i - 1.5) * step,
                            cells[0].width(), step) for i in range(3)]
        partial = self._config.get("face") == "arc" or face.height() < 152
        if partial:
            r = min(face.width() * .64, face.height() * .97)
            center = QPointF(face.center().x(), face.top() + r + 12)
        else:
            center, r = face.center(), min(face.width(), face.height()) / 2 - 12
        return face, cells, wide, center, r, partial

    def _origin(self):
        return 0.0 if self._config.get("card_up") == "north" else self._display

    def _other_angle(self):
        if self.angle_difference() is not None:
            return self._value(self._second) - self._origin()
        return None

    @staticmethod
    def _rim(center, radius):
        # 分段包住整圈分度与游标，含角度跨越四个轴时的极值。复用几何，不缓存实时读数。
        boxes = []
        outer = radius + 5
        inner = radius - 22
        for angle in range(0, 360, 18):
            points = [polar(center, r, a) for r in (outer, inner) for a in (angle, angle+18)]
            boxes.append(QPolygonF(points).boundingRect().adjusted(-2, -2, 2, 2))
        return tuple(boxes)

    def _update_data(self):
        if not self._running() or self._display is None or not self._ref("heading"):
            self._update_marks(None)
            return
        _, cells, wide, c, r, partial = self._layout()
        if not wide or partial or r < 256 or self._config.get("card_up") == "north":
            self._update_marks(None)
            return
        if self._rim_geometry != (c, r):
            self._rim_geometry = c, r
            self._rim_boxes = self._rim(c, r)
        boxes = [*cells, *self._rim_boxes]
        for angle in range(0, 360, 30):
            pos = polar(c, r*.78, angle-self._display)
            boxes.append(QRectF(pos.x()-22, pos.y()-14, 44, 28))
        if self._marine and (angle := self._other_angle()) is not None:
            a, b = polar(c, r*.32, angle), polar(c, r*.95, angle)
            margin = r*.01+10
            boxes.append(QRectF(a, b).normalized().adjusted(-margin, -margin, margin, margin))
            if self._config["show_gap"]:
                gap = delta(angle, 0)
                points = [polar(c, r*.5, arc_angle) for arc_angle in (0, gap)]
                if abs(gap) > 90:
                    points.append(polar(c, r*.5, 90 if gap > 0 else -90))
                boxes.append(QPolygonF(points).boundingRect().adjusted(-4, -4, 4, 4))
        self._update_marks((c, r), *boxes)

    def _background(self, p, center, radius):
        p.setBrush(ink("bg.muted"))
        p.setPen(pen("border.strong"))
        p.drawEllipse(disc(center, radius))

    def _center_marks(self, p, center, radius):
        p.setPen(pen("border.strong"))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(disc(center, radius * .62))
        self._body(p, center, radius, False)

    def _fixed_face(self, p, center, radius):
        self._background(p, center, radius)
        self._center_marks(p, center, radius)

    def _draw_card(self, p, center, radius, partial):
        origin = self._origin()
        ready = self._display is not None and self._ref("heading")
        # 只在圆盘中心与外圈文字明确分离时合并底层。北向朝上时船身会转动。
        fixed = ready and not partial and radius >= 256 and self._config.get("card_up") != "north"
        if fixed:
            self._static.base(p, self, (center, radius), lambda q: self._fixed_face(q, center, radius))
        else:
            self._background(p, center, radius)
        if not ready:
            message = self._text(self.quality("heading")) if self._display is None else self._text("reference")
            label(p, disc(center, radius).translated(0, -radius * .55 if partial else 0), message)
            return
        step = self._config.get("tick_deg", 5)
        ticks(p, center, radius - 1, -origin, 360, 360 // step, 30 // gcd(step, 30),
              length=min(12, radius * .11), minor=radius > 75)
        for i in range(0, 360, 30 if radius >= 108 else 90):
            cardinal = i % 90 == 0
            if cardinal:
                text = self._text(("north", "east", "south", "west")[i // 90])
            else:
                text = str(i if self._marine else i // 10)
            pos = polar(center, radius * .78, i - origin)
            label(p, QRectF(pos.x() - 18, pos.y() - 10, 36, 20), text,
                  "text.primary" if cardinal else "text.secondary",
                  "md" if radius >= 96 else "xs", weight="semibold")
        if not fixed and not partial:
            self._center_marks(p, center, radius)
        angle = self._other_angle()
        if angle is not None:
            self._other(p, center, radius, angle)
        marker(p, center, self._display - origin, radius - 6, 6, role="text.primary")

    def _body(self, p, center, radius, partial):
        if partial:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(ink("text.primary"))
        p.drawPolygon(QPolygonF([center + QPointF(x * radius, y * radius) for x, y in (
            (0, -.35), (.026, -.245), (.026, -.08), (.27, .04), (.27, .09), (.026, .045),
            (.026, .19), (.10, .245), (.10, .28), (0, .26), (-.10, .28), (-.1, .245),
            (-.026, .19), (-.026, .045), (-.27, .09), (-.27, .04), (-.026, -.08), (-.026, -.245)
        )]))

    def _other(self, p, center, radius, angle):
        marker(p, center, angle, radius - 11, 7, hollow=True)

    def _extra(self):
        if self.hasFocus() or self._hover or self._config.get("show_gap"):
            return self._text("gap"), self._gap_text()
        return "", ""

    def _draw(self, p, area):
        face, cells, wide, center, radius, partial = self._layout()
        if radius > 8:
            with clipped(p, face):
                self._draw_card(p, center, radius, partial)
        for field, box in zip(("heading", self._second), cells):
            readout(self, p, box, field, wide=wide, selected=field == self._inspect,
                    role="text.primary" if field == "heading" else (
                        "instrument.actual" if self._marine else "instrument.selected"))
        name, value = self._extra()
        if value:
            if len(cells) > 2:
                box = cells[2]
                label(p, box.adjusted(6, 0, 0, -box.height() / 2), name, "text.secondary", "sm",
                      align=Qt.AlignLeft)
                label(p, box.adjusted(6, box.height() * .37, 0, 0), value,
                      "instrument.actual", "title.md", align=Qt.AlignLeft, weight="medium")
            else:
                box = QRectF(face.x(), face.bottom() - 23, face.width(), 23)
                p.fillRect(box, ink("bg.base", .95))
                label(p, box, value, "instrument.actual", weight="medium")

    def mouseMoveEvent(self, event):
        angle = self._other_angle()
        _, cells, _, center, radius, _ = self._layout()
        over = cells[1].contains(event.position()) or (
            angle is not None and (event.position() - polar(center, radius - 4, angle)).manhattanLength()
            <= self._hit_size() / 2)
        if self._hover != over:
            self._hover = over
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)
