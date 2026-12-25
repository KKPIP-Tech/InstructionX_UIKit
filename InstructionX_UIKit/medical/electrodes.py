# -*- coding: utf-8 -*-
"""可缩放选取的电极布局，接触状态、阻抗读数与选择焦点独立。"""

from collections import Counter
from math import hypot, sqrt

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from .._instruments.drawing import disc
from ._reading_view import OK, ReadingView, display, reading
from ._render.controls import box
from ._render.view import clipped, ink, label, pen
from ._wave_scene import line
from .models import Electrode
from .source import MedicalError

INK = "medical.ink"
MUTED = "medical.muted"
TEAL = "medical.teal"
BASE = "bg.base"
AMBER = "warning.hover"
SIDES = ("good", "poor", "unknown", "expired", "offline", "missing", "invalid")


def _validate(event):
    reading(event)
    if event.values.get("contact", "unknown") not in ("good", "poor", "unknown"):
        raise MedicalError("electrode.contact")


def _contact(event, state):
    if state in OK:
        return event.values.get("contact", "unknown")
    return "unknown" if state == "waiting" else state


def _tone(state):
    if state == "good":
        return TEAL
    if state == "poor":
        return AMBER
    return MUTED


class ElectrodeMap(ReadingView):
    """头顶平面的电极与接触质量。电极键只在给定的布局和源代次中有效。"""

    electrode_selected = Signal(object)

    def __init__(self, parent=None, *, backend="auto", clock=None):
        super().__init__(parent, _validate, backend=backend, clock=clock, capacity=512)
        self._points = {}
        self._selection = None
        self._subtitle = self._caption = self._source = ""
        self._mode = "label"
        self._contacts = True
        self._zoom = 1.
        self._offset = QPointF()
        self._area = QRectF()
        self._centers = {}
        self._radius = 0.
        self._spacing = {}
        self._drag = None
        self._over = None

    @property
    def selected(self):
        return self._selection

    @property
    def zoom(self):
        return self._zoom

    def set_document(self, token, electrodes, readings=(), *, selected=None, source="", subtitle="", caption=""):
        """坐标右、前为正。换代清除旧事件、焦点和视图位置，验证失败保留完整旧布局。"""
        items = tuple(electrodes)
        if (len(items) > 512 or not all(isinstance(e, Electrode) for e in items)
                or any(not isinstance(v, str) for v in (source, subtitle, caption))):
            raise MedicalError("electrode.layout")
        points = {e.key: e for e in items}
        if len(points) != len(items) or selected is not None and selected not in points:
            raise MedicalError("electrode.key")
        self._readings.reset(token, points, readings)
        self._menu.close()
        self._buttons.clear()
        self._centers.clear()
        self._over = self._drag = self._hover = self._press = self._focus = None
        self._points = points
        self._selection = selected if selected is not None else next(iter(points), None)
        self._source, self._subtitle, self._caption = source, subtitle, caption
        cap = min(.24, 1.2/sqrt(max(1, len(items))))
        self._spacing = {
            e.key: min(cap, .84*min((hypot(e.x-f.x, e.y-f.y) for f in items
                                    if (e.x, e.y) != (f.x, f.y)), default=1.))
            for e in items
        }
        self.setAccessibleDescription("")
        self.reset_view()

    def clear(self):
        self.set_document(None, ())

    def apply_events(self, events):
        return self._readings.update_events(events)

    def status(self, key=None):
        key = key if key is not None else self._selection
        if key is None:
            return None
        result = self._readings.status(key)
        event = self._readings.display[key]
        result.update(display(event, result["state"]))
        result.update(electrode=self._points[key], contact=_contact(event, result["state"]))
        if not result["source"]:
            result["source"] = self._source
        return result

    def contact_counts(self):
        return dict(Counter(self.status(k)["contact"] for k in self._points))

    def select_electrode(self, key, *, locate=False):
        state = self.status(key)
        if state is None or key not in self._points:
            raise MedicalError("reading.key")
        self._selection = key
        e = self._points[key]
        if locate:
            self._offset = QPointF(-e.x, e.y)
        self.setAccessibleDescription(e.label + " · " + self._contact_name(state["contact"]))
        self._refresh()
        self.electrode_selected.emit(state)

    def set_display(self, mode):
        if mode not in ("label", "impedance"):
            raise MedicalError("electrode.mode")
        self._mode = mode
        self._refresh()

    def set_contact_visible(self, visible):
        self._contacts = bool(visible)
        self._refresh()

    def set_zoom(self, factor):
        self._scale(factor, self._area.center())

    def _scale(self, factor, anchor):
        if type(factor) not in (int, float) or not .5 <= factor <= 16:
            raise MedicalError("electrode.zoom")
        if self._radius > 0:
            self._move(self._offset + (anchor-self._area.center())*((self._zoom/factor-1)/self._radius))
        self._zoom = float(factor)
        self._refresh()

    def _move(self, offset):
        self._offset = offset/max(1., hypot(offset.x(), offset.y()))

    def reset_view(self):
        self._offset = QPointF()
        self._zoom = 1.
        self._refresh()

    def _contact_name(self, state):
        key = {"good": "emGood", "poor": "emPoor", "unknown": "emUnrated"}.get(state)
        return self._text(key) if key else self._quality(state)

    def _action(self, key):
        if key in ("label", "impedance"):
            self.set_display(key)
        elif key == "contacts":
            self.set_contact_visible(not self._contacts)
        elif key == "reset":
            self.reset_view()
        elif key == "zoom":
            self._choice(key, [(x, f"{x:.0%}") for x in (.5, 1., 1.5, 2., 3., 4., 8., 16.)],
                         self._zoom, self.set_zoom)
        elif key == "locate":
            self._choice(key, [(k, e.label + ("  ·  " + k if k != e.label else ""))
                               for k, e in self._points.items()], self.selected, self._locate)

    def _locate(self, key):
        if key in self._points:
            self.select_electrode(key, locate=True)

    def _electrode_at(self, pos):
        if not self._area.contains(pos):
            return None
        best = None
        distance = 32.
        for k, center in self._centers.items():
            d = hypot(pos.x()-center.x(), pos.y()-center.y())
            if d < distance and d <= max(self._size(k) + 3, 8):
                best, distance = k, d
        return best

    def wheelEvent(self, event):
        if self._points and self._area.contains(event.position()):
            factor = self._zoom * 1.18**min(8., max(-8., event.angleDelta().y()/120))
            self._scale(min(16., max(.5, factor)), event.position())
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._points and self._area.contains(event.position()):
            self._drag = event.position(), self._offset, self._electrode_at(event.position())
            self._focus = self._press = None
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self._drag:
            start, offset, key = self._drag
            if (pos-start).manhattanLength() > 4 and self._radius:
                self._drag = start, offset, None
                self._move(offset + (pos-start)/self._radius)
                self._refresh()
            event.accept()
            return
        key = self._electrode_at(pos)
        if key != self._over:
            self._over = key
            self._refresh()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._over = None
        self._refresh()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag:
            key, self._drag = self._drag[2], None
            if key is not None and key == self._electrode_at(event.position()):
                self.select_electrode(key)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        k = event.key()
        if self._points and k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            keys = list(self._points)
            step = 1 if k in (Qt.Key_Right, Qt.Key_Down) else -1
            key = keys[(keys.index(self._selection)+step) % len(keys)]
            self.select_electrode(key, locate=key not in self._centers)
        elif k in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            self.set_zoom(min(16, max(.5, self._zoom*(.8 if k == Qt.Key_Minus else 1.25))))
        elif k == Qt.Key_Home:
            self.reset_view()
        else:
            super().keyPressEvent(event)

    def _paint(self, p):
        self._buttons.clear()
        self._centers.clear()
        self._area = QRectF()
        w, h = self.width(), self.height()
        p.fillRect(QRectF(self.rect()), ink("bg.canvas"))
        if not self._points or w < 210 or h < 150:
            label(p, QRectF(self.rect()), self._text("emEmpty" if not self._points else "emTitle"), MUTED)
            return
        compact = w < 620
        header = 48 if not compact else 40
        foot = 34 if h >= 310 else 0
        margin = 12 if not compact else 6
        gap = 10 if not compact else 6
        p.fillRect(QRectF(0, 0, w, header), ink(BASE))
        x = w-margin
        for key, text, width, active in (
                ("reset", self._text("reset"), 60, False),
                ("zoom", f"{self._zoom:.0%}", 80, False),
                ("contacts", self._text("emContacts"), 96, self._contacts),
                ("impedance", self._text("emImpedance"), 88, self._mode == "impedance"),
                ("label", self._text("emLabels"), 88, self._mode == "label")):
            size = (w-margin*2-16)/5 if compact else width
            x -= size
            self._button(p, QRectF(x, header/2-14, size, 28), key, text, active, solid=key=="contacts",
                         compact=key in ("label", "impedance"), arrow=key=="zoom" and size>68)
            x -= 4 if compact or key == "impedance" else 10
        if not compact:
            n = label(p, QRectF(margin+4, 0, x-margin-6, header), self._text("emTitle"),
                      INK, "title.sm", weight="bold", align=Qt.AlignLeft)
            if x > n+margin+40:
                label(p, QRectF(margin+n+16, 0, x-n-margin-18, header), self._subtitle,
                      MUTED, "sm", align=Qt.AlignLeft)
        y = header+gap
        height = h-y-gap-foot
        if compact and h >= 265:
            details = min(154, max(72, height*.32))
            area = QRectF(margin, y, w-margin*2, height-details-gap)
            panel = QRectF(margin, area.bottom()+gap, w-margin*2, details)
        else:
            side = max(188, min(380, w*.36)) if not compact else 0
            area = QRectF(margin, y, w-margin*2-side-(gap if side else 0), height)
            panel = QRectF(w-margin-side, y, side, height)
        box(p, area, BASE, "border", 6)
        self._area = area.adjusted(2, 2, -2, -2)
        states = self._readings.visible_states()
        events = self._readings.display
        contacts = {k: _contact(e, states[k]) for k, e in events.items()}
        with clipped(p, self._area):
            self._head(p, states, events, contacts)
        if panel.width():
            box(p, panel, BASE, "border", 6)
            self._details(p, panel, contacts)
        if foot:
            p.fillRect(QRectF(0, h-foot, w, foot), ink(BASE))
            if w >= 680:
                label(p, QRectF(margin, h-foot, w*.4-margin, foot), self._text("emNote"),
                      MUTED, "sm", align=Qt.AlignLeft)
            label(p, QRectF(w*.4 if w >= 680 else margin, h-foot,
                            w*.6-margin if w >= 680 else w-margin*2, foot),
                  self._caption or self._subtitle, MUTED, "sm", align=Qt.AlignRight)

    def _size(self, key):
        return max(2.5, min(29., self._spacing[key]*self._radius/2))

    def _head(self, p, states, events, contacts):
        area = self._area
        r = max(4., min(area.height()*.411, area.width()*.37))*self._zoom
        self._radius = r
        mid = area.center()+self._offset*r
        cx, cy = mid.x(), mid.y()
        p.setPen(pen(MUTED, 1.3, opacity=.86))
        p.setBrush(ink("bg.canvas"))
        p.drawPolygon(QPolygonF([mid+QPointF(dx, dy)*r
                                 for dx, dy in ((-.16, -.97), (0, -1.13), (.16, -.97))]))
        for sign in (-1, 1):
            p.drawEllipse(QRectF(cx+(sign*1.006-.112)*r, cy-.23*r, .224*r, .46*r))
        p.drawEllipse(disc(mid, r))
        p.setBrush(Qt.NoBrush)
        p.setPen(pen(MUTED, .9, True, .36))
        for fraction in (.42, .84):
            p.drawEllipse(disc(mid, fraction*r))
        p.setPen(pen(MUTED, .85, opacity=.46))
        line(p, cx-r, cy, cx+r, cy)
        line(p, cx, cy-r, cx, cy+r)
        for sign in (-1, 1):
            p.drawPolyline(QPolygonF([mid + QPointF(sign*r*(.5-.27*t*t), r*.86*t)
                                     for t in (i/20 for i in range(-20, 21))]))
        if self._zoom <= 1.1 and area.width() > r*2.28 + 52:
            for sign, text in ((-1, "emLeft"), (1, "emRight")):
                label(p, QRectF(cx+sign*(1.13*r+16)-15, cy-14, 30, 28), self._text(text),
                      MUTED, "md", weight="semibold")
        if area.width() > 240 and area.height() > 150 and self._zoom <= 1.1:
            label(p, area.adjusted(14, 10, -8, 30).intersected(
                QRectF(area.left(), area.top(), 120, 34)), self._text("emHead"), MUTED, "sm",
                align=Qt.AlignLeft)
        for k, e in self._points.items():
            center = mid+QPointF(e.x, -e.y)*r
            if area.intersects(disc(center, self._size(k)+6)):
                self._centers[k] = center
        rated = any(s in ("good", "poor") for s in contacts.values())
        for k in sorted(self._centers, key=lambda k: k == self._selection):
            e = self._points[k]
            state = contacts[k] if self._contacts else None
            point = self._centers[k]
            dot = self._size(k)
            role = _tone(state)
            sel = k == self._selection
            if sel or k == self._over:
                p.setPen(pen("primary", 2 if sel else 1))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(point, dot+3.5))
            p.setPen(pen(role, 1.15, state is not None and state not in ("good", "poor")))
            p.setBrush(ink("warning.subtle" if state == "poor" else "success.subtle"
                           if state == "good" else "bg.base"))
            p.drawEllipse(disc(point, dot))
            p.setBrush(Qt.NoBrush)
            if dot >= 8:
                value = e.label
                if self._mode == "impedance":
                    value = display(events[k], states[k])["value"]
                    if value is None:
                        value = self._text("rdNoValue")
                scale = "xs" if dot < 15 else "sm" if dot < 20 else "md"
                width = label(p, QRectF(), value, role, scale, weight="semibold")
                if width <= dot*2:
                    label(p, disc(point, dot), value, role, scale, weight="semibold", elide=False)
            elif sel or state in ("good", "poor"):
                p.setPen(Qt.NoPen)
                p.setBrush(ink(role))
                p.drawEllipse(disc(point, dot*.52))
                p.setBrush(Qt.NoBrush)
            if (state in ("poor", "expired", "offline", "missing", "invalid")
                    or state == "unknown" and rated) and dot > 6:
                flag = point+QPointF(dot*.78, -dot*.79)
                p.setPen(Qt.NoPen)
                p.setBrush(ink(role))
                p.drawEllipse(disc(flag, 6.5))
                p.setBrush(Qt.NoBrush)
                if state == "expired":
                    p.setPen(pen(BASE, 1.2))
                    p.drawEllipse(disc(flag, 4.1))
                    p.drawPolyline(QPolygonF([flag+QPointF(0, -2.6), flag, flag+QPointF(2.6, 1.1)]))
                else:
                    sign = {"poor": "!", "offline": "×", "invalid": "!"}.get(state, "?")
                    label(p, disc(flag, 8), sign, BASE, "xs", weight="bold")
        k = self._over
        if k in self._centers and (self._size(k) < 15 or len(self._points[k].label) > 3):
            where = self._centers[k]
            width = min(160., area.width()-6)
            tip = QRectF(max(area.x()+2, min(area.right()-width-2, where.x()-width/2)),
                         where.y()-44 if where.y() > area.y()+46 else where.y()+18, width, 24)
            box(p, tip, BASE, "border.strong")
            label(p, tip, self._points[k].label, INK, "sm")

    def _details(self, p, panel, contacts):
        info = self.status()
        e = info["electrode"]
        width = panel.width()
        tall = panel.height() >= 238
        padding = 16 if width >= 278 and tall else 10
        x, y = panel.x()+padding, panel.y()+6
        w = width-2*padding
        base = self._contact_name(info["contact"]) if self._contacts else self._text("emHidden")
        tone = _tone(info["contact"]) if self._contacts else MUTED
        stamp, ttl = self._times(self._readings.display[e.key])
        frozen = info["frozen"]
        if tall:
            label(p, QRectF(x, y, w*.55, 30), self._text("emDetail"), INK, "lg",
                  weight="semibold", align=Qt.AlignLeft)
            self._button(p, QRectF(x+w*.57, y+3, w*.43, 24), "locate",
                         self._text("emLocate"), True, arrow=True)
            y += 34
        tag = QRectF(x+w*.65, y+5, w*.35, 24)
        box(p, tag, "warning.subtle" if tone == AMBER else "success.subtle" if tone == TEAL else "bg.muted")
        label(p, tag, base, tone, "sm", weight="medium")
        label(p, QRectF(x, y, w*.26, 34), e.label, "primary", "display" if w>=240 else "title.md",
              align=Qt.AlignLeft, weight="bold")
        value = info["value"]
        text = f"{value} {info['unit']}" if value is not None else self._text("rdNoValue")
        label(p, QRectF(x+w*.27, y, w*.37, 34), text, INK, "title.md" if w>=248 else "md",
              weight="semibold", align=Qt.AlignLeft)
        y += 36
        if not tall:
            label(p, QRectF(x, y, w*.62, 22), info["source"] or self._subtitle, MUTED, "sm",
                  align=Qt.AlignLeft)
            self._button(p, QRectF(x+w*.64, y, w*.36, 22), "locate", self._text("emLocate"), True, arrow=True)
            y += 24
        else:
            y += 8
            p.fillRect(QRectF(x, y, w, 1), ink("border"))
            y += 6
            details = [(self._text("emKey"), e.key), (self._text("emPos"), f"({e.x:+.3f}, {e.y:+.3f})"),
                       (self._text("rdSource"), info["source"] or self._text("rdNoValue"))]
            if stamp and not frozen and panel.height() >= 286:
                details.append((self._text("rdStamp"), "  ·  ".join(filter(None, (stamp, ttl)))))
            step = 26 if panel.height() >= 340 else 21
            for title, text in details:
                label(p, QRectF(x, y, w*.39, step), title, MUTED, "sm", align=Qt.AlignLeft)
                label(p, QRectF(x+w*.4, y, w*.6, step), text, INK, "sm", align=Qt.AlignRight)
                y += step
        if frozen or not self._contacts:
            if frozen:
                text = self._text("rdFrozen") + "  ·  " + self._text("rdInput", state=self._quality(info["input"]))
                rect = QRectF(x, min(y, panel.bottom()-24), w, 22)
                box(p, rect, "primary.subtle")
                label(p, rect, text, "primary", "sm", weight="semibold")
                y += 24
            if not self._contacts:
                return
        remain = panel.bottom()-y-8
        if remain < 30:
            return
        groups = {s: [] for s in SIDES}
        for k, s in contacts.items():
            groups[s].append(self._points[k].label)
        keys = [s for s in SIDES if groups[s] or (tall and s in SIDES[:3])]
        if remain > 94:
            p.fillRect(QRectF(x, y+6, w, 1), ink("border"))
            y += 10
            label(p, QRectF(x, y, w*.5, 26), self._text("emContacts"), INK, "md",
                  align=Qt.AlignLeft, weight="semibold")
            label(p, QRectF(x+w*.5, y, w*.5, 26), self._text("emCount", count=len(contacts)), MUTED,
                  "sm", align=Qt.AlignRight)
            y += 28
        step = w/len(contacts)
        start = x
        for s in keys:
            for _ in groups[s]:
                p.fillRect(QRectF(start, y+3, step-min(2, step*.15), 8), ink(_tone(s), .76))
                start += step
        y += 16
        remain = panel.bottom()-y-6
        if remain >= 19*len(keys):
            height = min(34., remain/len(keys))
            for s in keys:
                names = groups[s]
                box(p, QRectF(x, y+height/2-3, 6, 6), _tone(s), radius=3)
                label(p, QRectF(x+14, y, w*.64-14, height), self._contact_name(s), INK, "sm",
                      align=Qt.AlignLeft)
                value = str(len(names)) + (" / " + names[0] if len(names)==1 else "")
                label(p, QRectF(x+w*.64, y, w*.36, height), value, INK, "sm", align=Qt.AlignRight)
                y += height
        elif remain >= 16:
            text = "   ".join(f"{self._contact_name(k)} {len(groups[k])}" for k in keys if groups[k])
            label(p, QRectF(x, y, w, remain), text, INK, "sm", align=Qt.AlignLeft)
