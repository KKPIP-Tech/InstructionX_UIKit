# -*- coding: utf-8 -*-
"""关键帧曲线编辑。曲线上的时间为参数时域，横轴和播放头为项目时域。"""

from math import floor, hypot, isfinite

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainterPath
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._targets import edge_radius
from ..media._surface import Surface, ink
from ..media.curves import KeyCurve
from ..media.edits import EditSession, MediaEdit, identity
from ..media.sequence import EditConflict
from ..media.timing import MediaWindow
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .line_edit import LineEdit
from .segmented import SegmentedControl


class _Plot(Surface):
    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.drag = self.band = self.preview = None
        self.targets = []
        self.hint = None
        self.setMinimumHeight(220)

    def area(self):
        return QRectF(68, 44, max(1, self.width()-92), max(1, self.height()-64))

    def xy(self, frame, value):
        v, rect = self.owner, self.area()
        t = v.curve().project_at(frame)
        a, b = v._domain
        return QPointF(rect.x()+float(v._window.x(t, rect.width())),
                       rect.bottom()-(value-a)*rect.height()/(b-a))

    def at(self, pos):
        v, rect = self.owner, self.area()
        frame = v._window.at(pos.x()-rect.x(), rect.width())
        a, b = v._domain
        return float(v.curve().local_at(frame)), a+(rect.bottom()-pos.y())*(b-a)/rect.height()

    def _draw(self, p):
        v, rect = self.owner, self.area()
        self.targets = []
        self.hint = None
        curve = self.preview or v.curve()
        if not curve:
            p.text(rect, tr(v, "media.empty"), "text.secondary", "center")
            return
        p.box(rect, "bg.subtle", T("radius.sm"))
        a, b = v._domain
        n = max(1, min(8, floor(rect.height()/44)))
        for i in range(n+1):
            y = rect.bottom()-rect.height()*i/n
            p.line(rect.left(), y, rect.right(), y, "border.strong")
            p.text(QRectF(0, y-12, 60, 24), f"{a+(b-a)*i/n:.4g}"+curve.parameter.unit,
                   "text.secondary", "right", "xs")
        ticks = max(1, floor(rect.width()/82))
        for i in range(ticks+1):
            x = rect.x()+rect.width()*i/ticks
            p.line(x, rect.top(), x, rect.bottom(), "border")
            p.text(QRectF(x-36, 4, 72, 26), str(round(v._window.at(i, ticks))), "text.secondary", "center")
        path = QPainterPath()
        keys = curve.keys
        if keys:
            path.moveTo(self.xy(keys[0].frame, keys[0].value))
            for l, r in zip(keys, keys[1:]):
                if l.interpolation == "hold":
                    path.lineTo(self.xy(r.frame, l.value))
                if l.interpolation == "bezier":
                    path.cubicTo(self.xy(*l.handle("outgoing")), self.xy(*r.handle("incoming")),
                                 self.xy(r.frame, r.value))
                else:
                    path.lineTo(self.xy(r.frame, r.value))
            with p.clip(rect):
                fill = QPainterPath(path)
                fill.lineTo(self.xy(keys[-1].frame, a))
                fill.lineTo(self.xy(keys[0].frame, a))
                fill.closeSubpath()
                p.path(fill, ink("primary", .12))
                p.path(path, border="primary", width=2)
        else:
            y = self.xy(0, curve.base).y()
            p.lines(((x, y, x+5, y) for x in range(int(rect.left()), int(rect.right()), 10)), "primary", 2)
        head = rect.x()+float(v._window.x(v._position, rect.width()))
        if rect.left() <= head <= rect.right():
            p.line(head, 36, head, rect.bottom()+6, "primary", 1.5)
            p.polygon(((head-6, 30), (head+6, 30), (head, 38)), "primary")
        for i, k in enumerate(keys):
            selected = k.id in v._selected
            center = self.xy(k.frame, k.value)
            x, y = center.toTuple()
            if x < rect.left()-2 or x > rect.right()+2:
                continue
            if y < rect.top() or y > rect.bottom():
                p.text(QRectF(x-8, max(rect.top()-12, min(y, rect.bottom()-6)), 16, 16),
                       "↑" if y < rect.top() else "↓", "warning", "center")
                continue
            if selected:
                for side, enabled in (("incoming", i and keys[i-1].interpolation == "bezier"),
                                      ("outgoing", i+1 < len(keys) and k.interpolation == "bezier")):
                    if not enabled:
                        continue
                    pt = self.xy(*k.handle(side))
                    if pt == center:
                        continue
                    p.line(x, y, pt.x(), pt.y(), "primary", 1.5)
                    p.dot(pt.x(), pt.y(), 5, "bg.base", border="primary", width=2)
                    self.targets.append((pt, k, side))
            size = 8 if selected else 5
            p.polygon(((x, y-size), (x+size, y), (x, y+size), (x-size, y)),
                      "primary" if selected else "text.secondary")
            self.targets.append((center, k, "point"))
            if selected and v._selected[-1] == k.id:
                value = f"{k.frame}  /  {k.value:.5g}{curve.parameter.unit}"
                label = QRectF(x+12 if x+128 < rect.right() else x-126,
                               y+12 if y+38 < rect.bottom() else y-36, 114, 24)
                self.hint = label
                p.box(label, "bg.base", 4, border="border")
                p.text(label, value, "primary", "center", "sm", True)
        if self.band:
            p.box(self.band.normalized(), ink("primary", .12), border="primary")

    def mousePressEvent(self, event):
        v = self.owner
        if event.button() != Qt.LeftButton or not v.curve():
            return
        self.setFocus(Qt.MouseFocusReason)
        pos = event.position()
        radius = edge_radius(self, 13)
        for point, key, side in sorted(self.targets, key=lambda e: (hypot(*(pos-e[0]).toTuple()), e[2] == "point")):
            if hypot(*(point-pos).toTuple()) <= radius:
                if key.id not in v._selected:
                    v.select_keys((key.id,), notify=True)
                if not v.curve().parameter.read_only and not v._session.pending:
                    self.drag = side, pos, key, identity()
                return
        if self.hint and self.hint.contains(pos) and v._time.isEnabled():
            v._time.setFocus(Qt.MouseFocusReason)
            v._time.selectAll()
            return
        self.drag = "select", pos, None, identity()

    def _draft(self, pos):
        v = self.owner
        kind, start, key, op = self.drag
        if kind == "select":
            self.band = QRectF(start, pos)
            return None
        t, y = self.at(pos)
        a, b = self.at(start)
        curve = v.curve()
        try:
            if kind == "point":
                candidate = curve.move(v._selected, round(t-a), y-b)
            else:
                dx, dy = getattr(key, kind)
                candidate = curve.tangent(key.id, kind, dx+(t-a), dy+(y-b)) if start != pos else curve
        except EditConflict as exc:
            self.preview = None
            v._session.cancel()
            v._message(exc)
            return None
        self.preview = candidate
        return v._edit("keys", candidate, op)

    def mouseMoveEvent(self, event):
        if self.drag:
            edit = self._draft(event.position())
            if edit:
                self.owner._session.preview(edit)
            self.redraw()

    def mouseReleaseEvent(self, event):
        if not self.drag:
            return
        edit = self._draft(event.position())
        if self.band:
            box = self.band.normalized()
            self.owner.select_keys(tuple(k.id for pt, k, side in self.targets
                                         if side == "point" and box.contains(pt)), notify=True)
        self.drag = self.band = self.preview = None
        if edit:
            self.owner._session.submit(edit)
        self.redraw()

    def mouseDoubleClickEvent(self, event):
        if self.owner.curve() and event.button() == Qt.LeftButton:
            self.cancel()
            if not self.area().contains(event.position()):
                return
            if self.hint and self.hint.contains(event.position()):
                self.owner._time.setFocus(Qt.MouseFocusReason)
                return
            self.owner.insert_key(round(self.at(event.position())[0]))

    def cancel(self):
        self.drag = self.band = self.preview = None
        self.owner._session.cancel()
        self.redraw()

    def wheelEvent(self, event):
        if self.drag:
            return
        v, area = self.owner, self.area()
        f = min(v._window.duration, 1.25 if event.angleDelta().y() > 0 else .8)
        v._window = v._window.zoom(f, event.position().x()-area.x(), area.width())
        v.window_changed.emit(v._window)
        self.redraw()

    def event(self, event):
        if event.type() in (QEvent.Hide, QEvent.FocusOut, QEvent.WindowDeactivate, QEvent.UngrabMouse) and getattr(self, "drag", None):
            self.cancel()
        return super().event(event)


class KeyframeEditor(QWidget):
    """关键帧曲线、精确编辑和框选。宿主统一确认检查器与曲线的版本。"""

    active_key_changed = Signal(object, str, str)
    curve_changed = Signal(str, str)
    cancelled = Signal(object)
    keys_previewed = Signal(object)
    keys_requested = Signal(object)
    edit_rejected = Signal(object, str)
    window_changed = Signal(object)
    _modes = ("hold", "linear", "bezier")

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._session = EditSession(self)
        self._session.previewed.connect(self.keys_previewed)
        self._session.cancelled.connect(self.cancelled)
        self._session.requested.connect(self._refresh)
        self._session.requested.connect(self.keys_requested)
        self._session.rejected.connect(self.edit_rejected)
        self._curves, self._selected = (), ()
        self._domain, self._position = (0., 1.), 0
        self._window = MediaWindow(0, 1)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(T("layout.inline.gap"))
        top = ToolRow(self)
        title = QLabel(self)
        set_font(title, "title.sm", "semibold")
        bind_text(title, "media.curve")
        top.addWidget(title)
        self._picker = ComboBox(parent=self)
        self._mode = SegmentedControl(parent=self)
        bind_text(self._picker, "media.parameter", "accessibleName")
        bind_text(self._mode, "media.interpolation", "accessibleName")
        top.addWidget(self._picker, 1)
        top.addWidget(self._mode)
        col.addWidget(top)
        self._plot = _Plot(self, backend)
        bind_text(self._plot, "media.curve", "accessibleName")
        col.addWidget(self._plot, 1)
        self._primary = ComboBox(parent=self)
        self._time, self._value = LineEdit(parent=self), LineEdit(parent=self)
        self._linked = CheckBox(parent=self)
        bind_text(self._linked, "media.linkTangents")
        self._buttons = {}
        for key, slot in (("apply", self._apply), ("addHead", self._add),
                          ("remove", self._delete), ("fitValues", self.fit_values), ("cancel", self.cancel_edit)):
            btn = Button(parent=self)
            btn.clicked.connect(slot)
            bind_text(btn, "media."+key)
            self._buttons[key] = btn
        row = ToolRow(self)
        for child, key in ((self._primary, "curveKey"), (self._time, "frame"), (self._value, "value")):
            bind_text(child, "media."+key, "accessibleName")
            child.setMinimumWidth(56)
            row.addWidget(child, 1)
        row.addWidget(self._linked)
        for btn in self._buttons.values():
            row.addWidget(btn)
        col.addWidget(row)
        self._status = QLabel(self)
        self._status.setTextFormat(Qt.PlainText)
        set_font(self._status, "sm")
        col.addWidget(self._status)
        self._primary.activated.connect(self._select)
        self._time.textEdited.connect(self._preview_fields)
        self._value.textEdited.connect(self._preview_fields)
        self._linked.clicked.connect(self._preview_fields)
        self._picker.activated.connect(self._switch)
        self._mode.currentChanged.connect(self._interpolate)
        watch(self)
        self._retranslate()

    def curve(self):
        index = self._picker.currentIndex()
        return self._curves[index] if 0 <= index < len(self._curves) else None

    def viewport(self):
        return self._plot

    def _retranslate(self):
        self._mode.set_items([tr(self, "media."+k) for k in self._modes], emit=False)
        self._refresh()

    def set_curves(self, curves, *, revision, operation_id=None, reset=False):
        curves = tuple(curves)
        if any(not isinstance(c, KeyCurve) for c in curves):
            raise TypeError("需要 KeyCurve 序列")
        if not self._session.sync(revision, operation_id=operation_id, reset=reset):
            return False
        self._plot.cancel()
        old = self.curve()
        self._curves = curves
        self._picker.set_items([c.object_id+" / "+c.parameter.label for c in curves])
        index = next((i for i, c in enumerate(curves) if old and (c.object_id, c.parameter.path)
                      == (old.object_id, old.parameter.path)), 0)
        self._picker.setCurrentIndex(index)
        current = self.curve()
        if (not old or not current or reset or
                (old.object_id, old.parameter.path) != (current.object_id, current.parameter.path)):
            self._selected = ()
            self.fit_values()
        self._refresh()
        return True

    def set_window(self, start, end):
        self._window = MediaWindow(start, end)
        self._plot.redraw()

    def set_position(self, frame):
        self._position = frame
        self._update_status()
        self._plot.redraw()

    def set_domain(self, low, high):
        if not isfinite(low) or not isfinite(high) or low >= high:
            raise ValueError("显示域无效")
        self._domain = (low, high)
        self._plot.redraw()

    def fit_values(self):
        curve = self.curve()
        if curve:
            values = [curve.base]+[k.value for k in curve.keys]
            a, b = min(values), max(values)
            pad = max(curve.parameter.step, (b-a)*.1)
            self.set_domain(a-pad, b+pad)

    def select_curve(self, object_id, path, *, notify=False):
        """按宿主身份和参数路径定位。程序同步不发出用户切换信号。"""
        for index, curve in enumerate(self._curves):
            if (object_id, path) == (curve.object_id, curve.parameter.path):
                if self._picker.currentIndex() != index:
                    self._picker.setCurrentIndex(index)
                    self._switch(notify=notify)
                return True
        return False

    def selected_keys(self):
        return self._selected

    def select_keys(self, ids, *, notify=False):
        curve = self.curve()
        selected = tuple(dict.fromkeys(ids))
        if not curve or set(selected)-{k.id for k in curve.keys}:
            return False
        if self._selected != selected:
            self._plot.cancel()
        self._selected = selected
        self._refresh()
        if notify:
            self.active_key_changed.emit(selected, curve.parameter.path, curve.object_id)
        return True

    def _switch(self, *, notify=True):
        self._plot.cancel()
        self._selected = ()
        self.fit_values()
        self._refresh()
        if notify and (current := self.curve()):
            self.curve_changed.emit(current.object_id, current.parameter.path)

    def _select(self, index):
        self.select_keys((self._primary.itemData(index),), notify=True)

    def _edit(self, action, candidate, op=None):
        c = self.curve()
        return MediaEdit(action, self._session.revision, (c.object_id, c.parameter.path),
                         c, candidate, op or identity(), {"keys": self._selected, "domain": c.time_domain})

    def _message(self, exc):
        msg = {"collision": "keyCollision", "bounds": "bounds", "readonly": "readonly",
               "handle": "handle"}.get(getattr(exc, "code", None), "invalid")
        self._status.setText(tr(self, "media."+msg))

    def insert_key(self, frame):
        if not self.curve():
            return False
        self._plot.cancel()
        try:
            candidate, key = self.curve().insert(frame)
            if candidate is self.curve():
                return self.select_keys((key,), notify=True)
            return self._session.submit(self._edit("insert", candidate))
        except EditConflict as e:
            self._message(e)
            return False

    def _add(self):
        self.insert_key(round(self.curve().local_at(self._position)))

    def cancel_edit(self):
        """撤回尚未提交的精确输入或拖动草稿。"""
        self._plot.cancel()
        self._refresh()

    def _field_edit(self):
        c = self.curve()
        if not c or not self._selected or self._session.pending or c.parameter.read_only:
            return None
        try:
            value = float(self._value.text())
            if not c.parameter.validate(value):
                raise EditConflict("bounds")
            candidate = c.update(self._selected[-1], frame=int(self._time.text()),
                                 value=value, linked=self._linked.isChecked())
        except ValueError as exc:
            self._plot.cancel()
            if getattr(exc, "code", None) == "bounds":
                field = c.parameter
                lo = "−∞" if field.minimum is None else f"{field.minimum:g}"
                hi = "∞" if field.maximum is None else f"{field.maximum:g}"
                self._status.setText(tr(self, "media.keyBounds", value=self._value.text(), lo=lo, hi=hi,
                                        unit=field.unit))
            else:
                self._message(exc)
            return None
        draft = self._session.draft
        return self._edit("update", candidate, draft.operation_id if draft else None)

    def _preview_fields(self):
        if edit := self._field_edit():
            self._plot.preview = edit.after
            self._plot.redraw()
            self._session.preview(edit)
            self._update_status()

    def _apply(self):
        if edit := self._field_edit():
            self._plot.preview = None
            if not self._session.submit(edit):
                self._refresh()

    def _interpolate(self, index):
        if not self._selected:
            return
        self._plot.cancel()
        c = self.curve()
        try:
            for k in self._selected:
                c = c.update(k, interpolation=self._modes[index])
            self._session.submit(self._edit("interpolation", c))
        except EditConflict as e:
            self._message(e)
        self._refresh()

    def _delete(self):
        self._plot.cancel()
        self._session.submit(self._edit("delete", self.curve().remove(self._selected)))

    def hideEvent(self, event):
        if self._session.draft:
            self.cancel_edit()
        super().hideEvent(event)

    def reject_edit(self, operation_id, reason):
        if self._session.reject(operation_id, reason):
            self._refresh()
            self._status.setText(str(reason))
            return True
        return False

    def _refresh(self):
        curve = self.curve()
        self._primary.clear()
        keys = {k.id: k for k in curve.keys} if curve else {}
        self._selected = tuple(k for k in self._selected if k in keys)
        for k in keys.values():
            mode = tr(self, "media."+k.interpolation)
            link = "  ·  "+tr(self, "media.linkTangents") if k.linked else ""
            label = f"{k.frame}  /  {k.value:.5g}{curve.parameter.unit}"
            self._primary.addItem(label, k.id)
            self._primary.setItemData(self._primary.count()-1, f"{label}  ·  {mode}{link}", Qt.ToolTipRole)
        point = keys.get(self._selected[-1]) if self._selected else None
        enabled = bool(curve and not curve.parameter.read_only and not self._session.pending)
        for w in (self._value, self._time, self._mode, self._linked, self._buttons["apply"],
                  self._buttons["remove"], self._buttons["cancel"]):
            w.setEnabled(enabled and bool(point))
        self._buttons["addHead"].setEnabled(enabled)
        self._primary.setCurrentIndex(self._primary.findData(point.id) if point else -1)
        self._time.setText(str(point.frame) if point else "")
        self._value.setText(str(point.value) if point else "")
        self._linked.setChecked(bool(point and point.linked))
        if point:
            self._mode.set_current(self._modes.index(point.interpolation), animate=False, emit=False)
        self._update_status()
        self._plot.redraw()

    def _update_status(self):
        curve = self._plot.preview or self.curve()
        label = tr(self, "media.keyInfo", frame=self._position,
                   value=f"{curve.sample(curve.local_at(self._position)):.5g}",
                   unit=curve.parameter.unit) if curve else tr(self, "media.empty")
        if self._session.pending:
            label = tr(self, "media.pending")
        elif curve and curve.parameter.read_only:
            label += "  ·  " + tr(self, "media.readonly")
        self._status.setText(label)
