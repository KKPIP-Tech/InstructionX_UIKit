# -*- coding: utf-8 -*-
"""画面内的操作区域、键盘焦点、触发与原生选单。"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF
from PySide6.QtWidgets import QMenu

from .view import View, ink, pen, label


def box(p, rect, fill, border=None, radius=4, alpha=1.0):
    p.setPen(pen(border, 1) if border else Qt.NoPen)
    p.setBrush(ink(fill, alpha) if fill else Qt.NoBrush)
    if radius:
        p.drawRoundedRect(rect, radius, radius)
    else:
        p.drawRect(rect)
    p.setBrush(Qt.NoBrush)


def triangle(p, x, y, size, role, right=False):
    pts = ((-1, -1), (1, 0), (-1, 1)) if right else ((-1, -1), (1, -1), (0, 1))
    p.setPen(Qt.NoPen)
    p.setBrush(ink(role))
    p.drawPolygon(QPolygonF([QPointF(x + dx*size, y + dy*size) for dx, dy in pts]))
    p.setBrush(Qt.NoBrush)


class ActionView(View):
    """保留相同的绘制和命中矩形，键盘 F6 遍历，回车触发。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._buttons = {}
        self._hover = self._focus = self._press = None
        self._menu = QMenu(self)
        self._menu.triggered.connect(self._trigger)
        self._choices = None
        self._readonly = False

    def set_read_only(self, value):
        self._readonly = bool(value)
        self._refresh()

    def _button(self, p, rect, key, value, active=False, *, dark=False, arrow=False,
                solid=False, compact=False):
        if rect.width() < 12 or rect.height() < 12:
            return
        self._buttons[key] = rect, value
        over = key == self._hover or key == self._focus and self.hasFocus()
        if dark:
            bg = "medical.selected" if active or over else "medical.scope"
            line = "medical.caption" if over else None if active or compact else "medical.grid"
            fg = "medical.bright" if active or over or not compact else "medical.caption"
        else:
            bg = ("primary" if solid and active else "bg.base" if active or not compact
                  else "primary.subtle" if over else "bg.muted")
            fg = ("bg.base" if active and solid else "primary" if active else
                  "medical.muted" if compact else "medical.ink")
            line = "primary" if over else "border.strong" if not compact or active else None
        box(p, rect, bg, line)
        label(p, rect.adjusted(3, 0, -16 if arrow else -3, 0), value, fg, "sm",
              weight="semibold" if active else "medium")
        if arrow:
            x, y = rect.right()-15, rect.center().y()
            p.setPen(pen(fg, 1.2))
            p.drawPolyline(QPolygonF([QPointF(x-4, y-2), QPointF(x, y+2), QPointF(x+4, y-2)]))

    def _choice(self, key, options, selected, handler):
        self._menu.clear()
        self._choices = handler
        for value, text in options:
            action = self._menu.addAction(str(text))
            action.setData(value)
            action.setCheckable(True)
            action.setChecked(value == selected)
        self._menu.popup(self.mapToGlobal(self._buttons[key][0].bottomLeft().toPoint()))

    def _trigger(self, action):
        if self._choices is not None:
            self._choices(action.data())

    def _action(self, key):
        pass

    def _dispatch(self, key):
        layer = getattr(self, "_layer_tool", None)
        if layer is None or not layer.visible or not layer._action(key):
            self._action(key)

    def _hit(self, point):
        return next((key for key, (rect, _) in self._buttons.items() if rect.contains(point)), None)

    def mouseMoveEvent(self, event):
        key = self._hit(event.position())
        if key != self._hover:
            self._hover = key
            self.setCursor(Qt.PointingHandCursor if key else Qt.ArrowCursor)
            self._refresh()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover is not None:
            self._hover = None
            self.unsetCursor()
            self._refresh()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press = self._hit(event.position())
            if self._press is not None:
                self._focus = self._press
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._press is not None:
            key, self._press = self._press, None
            if self._hit(event.position()) == key:
                self._dispatch(key)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        keys = list(self._buttons)
        if event.key() == Qt.Key_F6 and keys:
            step = -1 if event.modifiers() & Qt.ShiftModifier else 1
            index = keys.index(self._focus) if self._focus in keys else (-1 if step > 0 else 0)
            self._focus = keys[(index+step) % len(keys)]
            self.setAccessibleDescription(self._buttons[self._focus][1])
            self._refresh()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self._focus in keys:
            self._dispatch(self._focus)
        else:
            super().keyPressEvent(event)
