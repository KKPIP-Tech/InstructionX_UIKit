# -*- coding: utf-8 -*-
"""视口内标注的设备绘制、列表与命中几何。"""

from math import cos, sin, tau, hypot

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from .._draw import draw_arc
from ._image_geometry import spacing
from ._render.controls import box
from ._render.view import label, ink, pen
from ._wave_scene import line
from .measurement import _ROI

_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter
_ACTIONS = ("select", "line", "angle", "ellipse", "arrow", "text", "undo")
_OTHER = ("point", "polygon", "polyline", "rectangle", "redo")
_UNIT = tuple((cos(i*tau/80), sin(i*tau/80)) for i in range(80))


class AnnotationScene:
    def _region(self):
        w, h = self.parent().width(), self.parent().height()
        side = min(350, max(254, w*.292)) if w >= 680 else 0
        bar = min(50, h*.22)
        return QRectF(0, bar, w-side, h-bar)

    def _action(self, key):
        if not key.startswith("mark:"):
            return False
        action = key[5:]
        view = self.parent()
        if action in ("more", "menu"):
            options = _OTHER if action == "more" else _ACTIONS+_OTHER
            view._choice(key, [("mark:"+v, self._name(v)) for v in options], "mark:"+self._mode, self._action)
        elif action == "undo":
            self.undo()
        elif action == "redo":
            self.redo()
        elif action == "reset":
            self.cancel()
            view.reset_view()
        elif action == "labels":
            self.set_labels_visible(not self._labels)
        elif action.startswith("@"):
            self.select(action[1:])
        elif action == "done":
            self._try(self.finish)
        elif action == "remove" and self._chosen:
            self._try(self.remove, self._chosen)
        elif action == "lock" and self._chosen:
            self._try(self.edit, self._chosen, locked=not self._items[self._chosen].metadata["locked"])
        elif action in _ACTIONS+_OTHER:
            self.set_tool(action)
        return True

    def _try(self, fn, *args, **kwargs):
        from .source import MedicalError
        try:
            fn(*args, **kwargs)
        except MedicalError as error:
            self.edit_rejected.emit(error.code)

    def _name(self, key):
        return self.parent()._text("markPick" if key == "select" else "mark"+key.capitalize())

    @staticmethod
    def _to_view(t, anchors):
        return t.map(QPolygonF([QPointF(x, y) for x, y in anchors]))

    def _ellipse(self, t, anchors):
        (x, y), (x1, y1) = anchors
        return self._to_view(t, (((x+x1+c*(x1-x))*.5, (y+y1+s*(y1-y))*.5) for c, s in _UNIT))

    def _rectangle(self, t, anchors):
        (x, y), (x1, y1) = anchors
        return self._to_view(t, ((x, y), (x, y1), (x1, y1), (x1, y)))

    def _value(self, key):
        item = self._items[key]
        reading = self._all_values[key]
        value = reading["value"]
        if value is None or isinstance(value, tuple):
            return item.metadata["text"] or (str(value) if value is not None else self._name(item.kind))
        return f'{value:.5g} {reading["unit"]}'.strip()

    def _style(self, kind):
        if kind in _ROI:
            return "medical.mint", "medical.teal"
        if kind in ("point", "text", "arrow"):
            return "medical.cyan", "primary"
        return "medical.amber", "warning"

    def _geometry(self, p, t, anchors, kind, selected):
        pts = self._to_view(t, anchors)
        role = self._style(kind)[0]
        p.setPen(pen(role, 1.6))
        p.setBrush(Qt.NoBrush)
        if len(pts) <= 1:
            p.drawEllipse(QRectF(pts[0].x()-4, pts[0].y()-4, 8, 8))
        elif kind in _ROI and (len(pts) >= 3 or kind != "polygon"):
            path = (self._ellipse(t, anchors) if kind == "ellipse" else
                    self._rectangle(t, anchors) if kind == "rectangle" else pts)
            p.setBrush(ink(role, .14))
            p.drawPolygon(path)
            p.setBrush(Qt.NoBrush)
            if kind == "ellipse":
                c = path.boundingRect().center()
                line(p, c.x()-4, c.y(), c.x()+4, c.y())
                line(p, c.x(), c.y()-4, c.x(), c.y()+4)
        else:
            p.setPen(pen("medical.image", 3.6))
            p.drawPolyline(pts)
            p.setPen(pen(role, 1.6))
            p.drawPolyline(pts)
            if kind == "arrow":
                delta = pts[1]-pts[0]
                axis = delta/max(.01, hypot(*delta.toTuple()))
                side = QPointF(-axis.y(), axis.x())*5
                c = pts[1]-axis*14
                p.setBrush(ink(role))
                p.drawPolygon(QPolygonF([pts[1], c-side, c+side]))
        if selected:
            p.setBrush(ink("medical.bar"))
            p.setPen(pen(role, 1.8))
            for pt in pts:
                p.drawEllipse(QRectF(pt.x()-5, pt.y()-5, 10, 10))
            p.setBrush(Qt.NoBrush)
        return pts.boundingRect().center()

    def _draw(self, p, rect):
        t = self.parent()._mapping()
        labels = {}
        from collections import deque
        recent = deque(maxlen=12)
        for item in self.items():
            key = item.key
            if self._drag and self._drag[0] == key and self._hover:
                continue
            c = self._geometry(p, t, item.anchors, item.kind, key == self._chosen)
            if not rect.contains(c) or not self._labels and item.kind != "text":
                continue
            role, _ = self._style(item.kind)
            text = self.parent()._text("markTag", number=f"{self._numbers[key]:02}", text=self._value(key))
            w = min(184, max(94, len(text)*8+20), rect.width()*.45)
            side = 1 if c.x()+w+80 < rect.right() else -1
            if item.kind == "arrow":
                c = t.map(QPointF(*item.anchors[0]))
                side = -1 if c.x() > w+50 else 1
            x = c.x()+54 if side > 0 else c.x()-w-54
            x = max(rect.left()+4, min(rect.right()-w-4, x))
            y = max(rect.top()+6, min(rect.bottom()-32, c.y()-64 if c.y() > rect.top()+88 else c.y()+36))
            target = QRectF(x, y, w, 26)
            for _ in range(4):
                if any(target.intersects(r) for r in recent):
                    target.translate(0, 30 if target.bottom()+30 < rect.bottom() else -58)
                else:
                    break
            recent.append(target)
            labels[key] = target
            edge = target.left() if side == 1 else target.right()
            base = target.center().y()
            p.setPen(pen(role, 1.2))
            line(p, c.x(), c.y(), edge-20*side, base)
            line(p, edge-20*side, base, edge, base)
            box(p, target, "medical.bar", role, 4)
            label(p, target.adjusted(4, 0, -4, 0), text, role, "sm", weight="semibold")
        self._labels_at = labels
        if self._hover or self._pending:
            key = self._drag[0] if self._drag else None
            self._geometry(p, t, self._hover or self._pending, self._items[key].kind if key else self._mode, True)

    def _icon(self, p, name, x, y, role):
        if name == "line":
            self.parent()._symbol(p, "measure", x, y, role)
            return
        p.setPen(pen(role, 1.5))

        def stroke(*points):
            p.drawPolyline(QPolygonF([QPointF(x+dx, y+dy) for dx, dy in points]))

        if name == "select":
            stroke((-7, -8), (7, 0), (0, 1), (-2, 8), (-7, -8))
        elif name == "angle":
            stroke((4, -8), (-7, 7), (9, 7))
            stroke((-3, 2), (1, 5), (1, 7))
        elif name == "ellipse":
            p.drawEllipse(QRectF(x-9, y-6, 18, 12))
        elif name == "arrow":
            stroke((-7, 7), (7, -7), (-2, -7))
            stroke((7, -7), (7, 2))
        elif name == "text":
            stroke((-7, -3), (-7, -7), (7, -7), (7, -3))
            stroke((0, -7), (0, 7))
            stroke((-4, 7), (4, 7))
        else:
            stroke((-3, -7), (-8, -2), (-3, 3))
            stroke((-8, -2), (1, -2))
            draw_arc(p, QRectF(x-4, y-2, 10, 10), 90, -180, pen(role, 1.6))

    def _chrome(self, p, rect):
        view = self.parent()
        w = view.width()
        y = rect.y()*.5
        view._slider = QRectF()
        p.fillRect(QRectF(0, 0, w, rect.y()), ink("bg.base"))
        if w < 720:
            view._button(p, QRectF(8, y-15, min(166, w*.4), 30), "mark:menu",
                         self._name(self._mode), arrow=True)
        else:
            step = min(106, (w-178)/7)
            for i, name in enumerate(_ACTIONS):
                pos = 10+i*step
                key = "mark:"+name
                r = QRectF(pos, y-15, step-4, 30)
                active = name == self._mode
                view._buttons[key] = r, self._name(name)
                if active or key == view._hover or view._focus == key and view.hasFocus():
                    box(p, r, "primary.subtle" if active else "bg.muted")
                role = "primary" if active else "medical.muted"
                self._icon(p, name, pos+18, y, role)
                label(p, r.adjusted(28, 0, -3, 0), self._name(name), role, "sm",
                      weight="semibold" if active else "medium")
            view._button(p, QRectF(10+step*7, y-15, 70, 30), "mark:more",
                         self._name(self._mode if self._mode in _OTHER else "more"), arrow=True)
        finish = self._pending and self._mode in ("polygon", "polyline")
        view._button(p, QRectF(w-82, y-15, 70, 30), "mark:done" if finish else "mark:reset",
                     self._name("done") if finish else view._text("reset"))
        if w > rect.right():
            self._inspector(p, QRectF(rect.right(), rect.top(), w-rect.width(), rect.height()))

    def _inspector(self, p, rect):
        view = self.parent()
        text = view._text
        x, y = rect.x()+16, rect.y()+12
        width = rect.width()-32
        p.fillRect(rect, ink("bg.base"))
        p.setPen(pen("border", 1))
        line(p, rect.x(), rect.y(), rect.x(), rect.bottom())
        line(p, rect.x(), rect.top(), rect.right(), rect.top())
        label(p, QRectF(x, y, width*.62, 30), text("markList"), "medical.ink", "md", align=_LEFT,
              weight="bold")
        count = (text("markUnknown", count=len(self._invalid)) if self._invalid else
                 text("markNumber", n=len(self._numbers)))
        label(p, QRectF(x+width*.55, y, width*.45, 30), count,
              "warning" if self._invalid else "primary", "sm", align=_RIGHT)
        y += 44
        self._page_size = max(1, int((rect.height()-310)//44))
        self._offset = max(0, min(self._offset, len(self._numbers)-self._page_size))
        for key in tuple(self._numbers)[self._offset:self._offset+self._page_size]:
            item = self._items[key]
            active = self._chosen == key
            r = QRectF(x, y, width, 38)
            name = f'{self._numbers[key]:02} '+self._name("segment" if item.kind == "line" else item.kind)
            view._buttons["mark:@"+key] = r, name
            box(p, r, "primary.subtle" if active else "bg.base", "primary" if active else "border")
            p.setPen(Qt.NoPen)
            p.setBrush(ink(self._style(item.kind)[1]))
            p.drawEllipse(QRectF(x+12, y+15, 8, 8))
            p.setBrush(Qt.NoBrush)
            label(p, r.adjusted(28, 0, -width*.49, 0), name, "medical.ink", "sm", align=_LEFT)
            label(p, r.adjusted(width*.54, 0, -12, 0), self._value(key), "primary", "sm",
                  align=_RIGHT, weight="semibold")
            y += 44
        y += 12
        item = self._items.get(self._chosen)
        bottom = rect.bottom()
        if y < bottom-110 and item:
            p.setPen(pen("border", 1))
            line(p, x, y, x+width, y)
            kind = self._name("segment" if item.kind == "line" else item.kind)
            label(p, QRectF(x, y+4, width, 34), text("markActive", kind=kind),
                  "medical.ink", "sm", weight="bold", align=_LEFT)
            y += 38
            geo = self._origin.geometry
            source = text("markSpacingTag") if geo.calibration.startswith("0028,0030") else geo.calibration
            rows = [("markSpace", text("markSource")), ("markCal", source or text("uncalibrated"))]
            if geo.calibrated:
                sx, sy = spacing(geo)
                rows.append(("markSpacing", f"{sx:g} × {sy:g} {geo.unit}"))
            if item.kind in _ROI:
                info = self._all_values[item.key].get("statistics")
                rows.insert(0, ("markCount", str(info["count"]) if info else text("markPending")))
                if info and info["count"]:
                    rows.insert(1, ("markMean", f'{info["mean"]:.5g} / {info["std"]:.5g} {info["unit"]}'))
                    rows.insert(2, ("markExtrema", f'{info["minimum"]:.5g} / {info["maximum"]:.5g}'))
            for name, value in rows:
                if y+26 > bottom-96:
                    break
                label(p, QRectF(x, y, width*.46, 26), text(name), "medical.muted", "sm", align=_LEFT)
                label(p, QRectF(x+width*.43, y, width*.57, 26), value, "medical.ink", "sm", align=_RIGHT)
                y += 26
        if rect.height() > 200:
            view._buttons["mark:labels"] = (QRectF(x, bottom-84, width, 30), text("markLabels"))
            box(p, QRectF(x+1, bottom-76, 14, 14), "primary" if self._labels else "bg.base",
                "primary" if self._labels else "border.strong", 3)
            if self._labels:
                p.setPen(pen("bg.base", 1.5))
                line(p, x+4, bottom-69, x+7, bottom-66)
                line(p, x+7, bottom-66, x+12, bottom-73)
            label(p, QRectF(x+22, bottom-84, width-22, 30), text("markLabels"), "medical.ink",
                  "sm", align=_LEFT)
        if item and rect.height() > 160 and self._editable():
            locked = item.metadata["locked"]
            view._button(p, QRectF(x, bottom-44, width*.5-4, 30), "mark:lock",
                         text("markUnlock" if locked else "markLock"))
            if not locked:
                view._button(p, QRectF(x+width*.5+4, bottom-44, width*.5-4, 30),
                             "mark:remove", text("markRemove"))
