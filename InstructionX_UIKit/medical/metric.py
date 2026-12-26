# -*- coding: utf-8 -*-
"""无内置量程或判读规则的设备读数单元。"""

from math import isfinite

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QPolygonF

from ..tokens import TokenState
from ._reading_view import OK, ReadingView, display, number, reading
from ._render.controls import box
from ._render.view import ink, label, pen
from ._wave_scene import AMBER, BAR, BRIGHT, CAPTION, CYAN, GRID, MINT, SCOPE, VIOLET, line
from .documents import DisplayEvent
from .models import DocumentRef
from .source import MedicalError


_COLORS = {"mint": MINT, "cyan": CYAN, "violet": VIOLET, "amber": AMBER,
           "rose": "medical.rose", "neutral": BRIGHT, "muted": CAPTION}


def _valid(event):
    reading(event)
    v = event.values
    if v.get("value") is None and event.quality in OK:
        raise MedicalError("metric.value")
    if v.get("mode", "line") not in ("line", "step", "points"):
        raise MedicalError("metric.mode")
    if "secondary" in v:
        extra = v["secondary"]
        if not (isinstance(extra, tuple) and len(extra) == 3 and all(
                isinstance(extra[i], str) and len(extra[i]) <= 256 for i in (0, 2)) and (
                number(extra[1]) or isinstance(extra[1], str) and 0 < len(extra[1]) <= 256)):
            raise MedicalError("metric.secondary")
    trend = v.get("trend", ())
    if not isinstance(trend, tuple) or len(trend) > 4096:
        raise MedicalError("metric.trend")
    previous = None
    for item in trend:
        if (not isinstance(item, tuple) or len(item) != 2 or not number(item[0])
                or item[1] is not None and not number(item[1])
                or previous is not None and item[0] <= previous):
            raise MedicalError("metric.trend")
        previous = item[0]
    if len(trend) > 1 and not isfinite(trend[-1][0]-trend[0][0]):
        raise MedicalError("metric.trend")
    values = [y for x, y in trend if y is not None]
    if values and not isfinite(max(values)-min(values)):
        raise MedicalError("metric.trend")


class MetricTile(ReadingView):
    """一个指标一个来源键。点击与回车仅发送激活事件，宿主决定后续动作。"""

    _preferred = "raster"
    metric_activated = Signal(object)

    def __init__(self, parent=None, *, clock=None):
        super().__init__(parent, _valid, backend="raster", clock=clock, capacity=1)
        self._accent = BRIGHT
        self._key = None
        self._active_hover = False
        self._pressed = False

    def sizeHint(self):
        return QSize(316, 220)

    def minimumSizeHint(self):
        return QSize(140, 94)

    def set_accent(self, name):
        """选择主题色名，不关联任何测量类别、严重度或数值范围。"""
        if not isinstance(name, str) or name not in _COLORS:
            raise MedicalError("metric.accent")
        self._accent = _COLORS[name]
        self._refresh()

    def set_document(self, event):
        if event is None:
            self.clear()
            return
        if not isinstance(event, DisplayEvent) or not isinstance(event.ref, DocumentRef):
            raise MedicalError("reading.snapshot")
        self._readings.reset(event.ref.token, (event.ref.key,), (event,))
        self._key = event.ref.key
        self._pressed = False
        self._describe()

    def set_source(self, token, key):
        self._readings.reset(token, (key,))
        self._key = key
        self._pressed = False
        self._describe()

    def clear(self):
        self._readings.reset(None, ())
        self._key = None
        self._pressed = False
        self.setAccessibleDescription("")

    def status(self):
        if self._key is None:
            return None
        result = self._readings.status(self._key)
        event = self._readings.display[self._key]
        result.update(display(event, result["state"]))
        fields = event.values if event else {}
        result.update(label=fields.get("label", self._key), name=fields.get("name", ""),
                      note=fields.get("note", ""), trend=fields.get("trend", ()),
                      mode=fields.get("mode", "line"),
                      secondary=fields.get("secondary") if result["state"] in OK else None)
        return result

    def _badge(self, state):
        if state["frozen"]:
            return self._text("rdFrozen")
        return self._quality(state["state"])

    def _describe(self):
        info = self.status()
        if info is None:
            return
        value = info["value"]
        fields = [info["label"], info["name"], self._badge(info), self._quality(info["state"])
                  if info["frozen"] else "", str(value) if value is not None else "",
                  info["unit"], info["source"], info["stamp"]]
        if info["quality_bits"] is not None:
            fields.append(self._text("rdQuality") + " " + str(info["quality_bits"]))
        if info["frozen"]:
            fields.append(self._text("rdInput", state=self._quality(info["input"])))
        self.setAccessibleDescription(" · ".join(v for v in fields if v))

    def _changed(self):
        if not self._running() and self._key in self._readings.latest:
            self._describe()
        super()._changed()

    def _refresh(self):
        if getattr(self, "_key", None) in getattr(getattr(self, "_readings", None), "latest", {}):
            self._describe()
        super()._refresh()

    def _activate(self):
        if self._key is not None:
            self.metric_activated.emit(self.status())

    def enterEvent(self, event):
        self._active_hover = True
        self._refresh()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._active_hover = False
        super().leaveEvent(event)
        self._refresh()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self._refresh()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._pressed and event.button() == Qt.LeftButton:
            self._pressed = False
            self._refresh()
            if self.rect().contains(event.position().toPoint()):
                self._activate()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if not event.isAutoRepeat():
                self._activate()
            event.accept()
        else:
            super().keyPressEvent(event)

    def _paint(self, p):
        bounds = QRectF(self.rect())
        p.fillRect(bounds, ink(SCOPE))
        focus = self.hasFocus() or self._active_hover
        box(p, bounds.adjusted(1, 1, -1, -1), "medical.selected" if self._pressed else BAR,
            self._accent if focus else GRID, 8)
        info = self.status()
        if not info or self.width() < 120 or self.height() < 82:
            label(p, bounds, self._text("waiting"), CAPTION)
            return
        w, h = self.width(), self.height()
        compact = h < 148 or w < 204
        gap = 10 if compact else 16
        width = w-2*gap
        top = 4 if compact else 10
        name = info["label"]
        shown = info["state"]
        badge = self._badge(info)
        badge_color = (CYAN if info["frozen"] else MINT if shown == "valid" else VIOLET
                       if shown == "intermittent" else AMBER if shown in ("expired", "offline") else CAPTION)
        sw = min(width*.48, max(44., label(p, QRectF(), badge, badge_color, "xs")+20))
        flag = QRectF(w-gap-sw, top+2, sw, 22)
        box(p, flag, badge_color, alpha=.13)
        label(p, flag, badge, badge_color, "xs", weight="medium")
        available = max(0, width-sw-6)
        n = label(p, QRectF(gap, top, available, 26), name, self._accent, "md" if compact else "lg",
                  weight="semibold", align=Qt.AlignLeft)
        if info["name"] and available-n > 42:
            label(p, QRectF(gap+n+12, top, available-n-12, 26), info["name"], BRIGHT,
                  "sm", align=Qt.AlignLeft)
        value = info["value"]
        tint = self._accent if value is not None else CAPTION
        y = top+26
        bottom = h-(26 if compact else 36)
        stamp, ttl = self._times(self._readings.display[self._key])
        if info["frozen"]:
            stamp = self._text("freezeAt", time=stamp) if stamp else self._text("rdFrozen")
        elif shown in ("offline", "expired", "missing", "invalid") and stamp:
            key = "rdLast" if self._readings.display[self._key].quality in OK else "rdUpdated"
            stamp = self._text(key, stamp=stamp)
        detail = []
        if info["frozen"]:
            detail.append(self._text("rdInput", state=self._quality(info["input"])))
        if info["quality_bits"] is not None:
            detail.append(self._text("rdQuality") + " " + str(info["quality_bits"]))
        if ttl:
            detail.append(ttl)
        if info["note"]:
            detail.append(info["note"])
        room = bottom-y
        detail_h = 20 if detail and room >= 60 else 0
        body_h = room-detail_h
        extra = info["secondary"]
        trend = info["trend"]
        lower = 0
        if extra and body_h >= 58:
            lower = min(42, body_h*.39)
        elif trend and body_h >= 62:
            lower = max(22, body_h*.43)
        upper = body_h-lower
        self._value(p, QRectF(gap, y, width, upper), value, info["unit"], tint)
        if lower:
            area = QRectF(gap, y+upper, width, lower)
            if extra:
                n = label(p, QRectF(gap, area.y(), width*.38, lower), extra[0], CAPTION, "sm",
                          align=Qt.AlignLeft)
                self._value(p, area.adjusted(min(width*.4, n+12), 0, 0, 0), extra[1], extra[2], tint)
            else:
                self._trend(p, area.adjusted(1, 4, -1, -6), trend, info["mode"], tint)
        if detail_h:
            label(p, QRectF(gap, bottom-detail_h, width, detail_h), "  ·  ".join(detail),
                  CAPTION if info["input"] in OK else AMBER, "xs", align=Qt.AlignLeft)
        p.fillRect(QRectF(gap, bottom, width, 1), ink(GRID))
        if not detail_h and info["frozen"]:
            source = self._text("rdInput", state=self._quality(info["input"]))
        else:
            source = info["source"]
        right = min(width*.68, label(p, QRectF(), stamp, CAPTION, "xs")) if stamp else 0
        label(p, QRectF(gap, bottom, width-right-4, h-bottom), source, CAPTION, "xs",
              align=Qt.AlignLeft)
        label(p, QRectF(w-gap-right-1, bottom, right+1, h-bottom), stamp, CAPTION,
              "xs", align=Qt.AlignRight)

    def _value(self, p, area, value, unit, tint):
        # 读数不可截断为另一串表面可信的数字。宽度不足时整体替换为非数值占位。
        text = self._text("rdNoValue") if value is None else str(value)
        n = 0
        if unit:
            n = label(p, QRectF(), unit, CAPTION, "md")
            if n > area.width()*.46:
                label(p, area, self._text("rdNoValue"), CAPTION)
                return
            label(p, area, unit, CAPTION, "md", align=Qt.AlignRight)
            n += 10
        rect = area.adjusted(0, 0, -n, 0)
        font = TokenState.instance().font("hero", "bold")
        font.setPixelSize(max(12, min(92, int(rect.height()*.82))))
        metrics = QFontMetricsF(font)
        width = metrics.horizontalAdvance(text)
        if width > rect.width():
            font.setPixelSize(max(11, int(font.pixelSize()*rect.width()/width)))
            metrics = QFontMetricsF(font)
        if metrics.horizontalAdvance(text) > rect.width():
            text = self._text("rdNoValue")
        p.setPen(ink(tint))
        p.setFont(font)
        p.drawText(rect, int(Qt.AlignLeft | Qt.AlignVCenter | Qt.TextSingleLine), text)

    def _trend(self, p, rect, data, mode, role):
        for k in (0, .5, 1):
            p.setPen(pen(GRID, .8, True, .84))
            y = rect.top()+rect.height()*k
            line(p, rect.left(), y, rect.right(), y)
        values = [value for _, value in data if value is not None]
        if not values:
            return
        lo, hi = min(values), max(values)
        a, b = data[0][0], data[-1][0]
        width = (b-a) or 1
        height = (hi-lo) or 1
        pts = []
        last = None
        for t, value in data:
            if value is None:
                if len(pts) > 1:
                    p.setPen(pen(role, 1.45))
                    p.drawPolyline(QPolygonF(pts))
                pts.clear()
                last = None
                continue
            x = rect.left()+(t-a)/width*rect.width()
            y = rect.bottom()-((value-lo)/height if lo != hi else .5)*rect.height()
            here = QPointF(x, y)
            if last is not None and mode == "step":
                pts.append(QPointF(x, last.y()))
            if mode != "points":
                pts.append(here)
            if mode == "points" or last is None:
                p.setPen(pen(role, 2.5))
                p.drawPoint(here)
            last = here
        if len(pts) > 1:
            p.setPen(pen(role, 1.45))
            p.drawPolyline(QPolygonF(pts))
        if last is not None:
            p.setPen(pen(role, 4.5))
            p.drawPoint(last)
