# -*- coding: utf-8 -*-
"""检视器构图草稿。图像采样、蒙版和裁切手柄共享源坐标。"""

from dataclasses import replace
from math import atan2, degrees, hypot

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._targets import edge_radius
from ..media._surface import ink
from ..media.composition import CropConstraints, MediaTransform
from ..media.edits import EditSession, MediaEdit, identity
from ..media.sequence import EditConflict
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .dialog import overlay_color
from .line_edit import LineEdit


_CORNERS = (("nw", 0, 0), ("ne", 1, 0), ("se", 1, 1), ("sw", 0, 1))
_SIDES = (("n", .5, 0), ("e", 1, .5), ("s", .5, 1), ("w", 0, .5))


class CropPanel(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.viewer = owner
        self.session = EditSession(self)
        self.session.requested.connect(owner.transform_requested)
        self.session.previewed.connect(owner.transform_previewed)
        self.session.cancelled.connect(owner.cancelled)
        self.session.rejected.connect(owner.edit_rejected)
        self.limits = CropConstraints()
        self.base = self.draft = self.drag = None
        self.op = identity()
        self.busy = self.invalid = self.dirty = False
        self.setMinimumWidth(184)
        self.setMaximumWidth(228)
        col = QVBoxLayout(self)
        space = T("layout.inline.gap")
        col.setContentsMargins(space, space, space, space)
        col.setSpacing(space)
        title = QLabel(self)
        set_font(title, "title.sm", "semibold")
        bind_text(title, "media.cropBounds")
        col.addWidget(title)
        form = QGridLayout()
        form.setSpacing(space)
        self.fields = {}
        for i, key in enumerate(("x", "y", "cropWidth", "cropHeight", "rotation", "pivot")):
            label = QLabel(self)
            bind_text(label, "media."+key)
            edit = self.fields[key] = LineEdit(parent=self)
            bind_text(edit, "media."+key, "accessibleName")
            label.setBuddy(edit)
            edit.setMinimumWidth(76)
            edit.textEdited.connect(self._typed)
            edit.returnPressed.connect(self._validate)
            form.addWidget(label, i, 0)
            form.addWidget(edit, i, 1)
        col.addLayout(form)
        self.ratio = ComboBox(parent=self)
        bind_text(self.ratio, "media.cropRatio", "accessibleName")
        self.ratio.activated.connect(self._ratio)
        col.addWidget(self.ratio)
        mirrors = QHBoxLayout()
        mirrors.setSpacing(space)
        self.mx, self.my = CheckBox(parent=self), CheckBox(parent=self)
        for key, check in (("mirrorX", self.mx), ("mirrorY", self.my)):
            bind_text(check, "media."+key)
            mirrors.addWidget(check)
            check.clicked.connect(self._validate)
        col.addLayout(mirrors)
        buttons = QHBoxLayout()
        buttons.setSpacing(space)
        self.reset, self.apply = Button(parent=self), Button(parent=self, variant="primary")
        bind_text(self.reset, "media.reset")
        bind_text(self.apply, "media.apply")
        self.reset.clicked.connect(self.reset_draft)
        self.apply.clicked.connect(self.submit)
        buttons.addWidget(self.reset)
        buttons.addWidget(self.apply)
        col.addStretch()
        col.addLayout(buttons)
        self.hide()
        owner.add_layer(self.paint_layer)
        watch(self)
        self._retranslate()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(ink("bg.subtle"))
            r = T("radius.md")
            p.drawRoundedRect(self.rect(), r, r)

    def _retranslate(self):
        self.ratio.clear()
        self.ratio.addItem(tr(self, "media.freeCrop"), None)
        if self.viewer._frame:
            w, h = self.viewer._frame.source_size
            self.ratio.addItem(tr(self, "media.originalCrop"), (w, h))
        for pair in ((16, 9), (4, 3), (1, 1), (9, 16)):
            self.ratio.addItem(f"{pair[0]} : {pair[1]}", pair)
        ratio = self.limits.ratio
        if ratio:
            self.ratio.setCurrentText(f"{ratio.numerator} : {ratio.denominator}")
            if not self.ratio.currentIndex():
                pair = (ratio.numerator, ratio.denominator)
                self.ratio.addItem(f"{pair[0]} : {pair[1]}", pair)
                self.ratio.setCurrentIndex(self.ratio.count()-1)
        self._display()

    def clear(self):
        self.session.sync(0, reset=True)
        self.drag = self.draft = self.base = None
        self.invalid = self.dirty = False
        self.op = identity()
        self._display()

    def sync(self, value, revision, op=None, reset=False):
        if not isinstance(value, MediaTransform):
            raise TypeError("需要 MediaTransform")
        if self.viewer._frame:
            self._check(value)
        if not self.session.sync(revision, operation_id=op, reset=reset):
            return False
        self.drag = None
        self.session.cancel()
        self.base = self.draft = value
        self.invalid = self.dirty = False
        self.op = identity()
        self._retranslate()
        self._repaint()
        return True

    def _check(self, value):
        self.limits.check(value.bounds, self.viewer._frame.source_size)
        if self.limits.limit_pivot and any(not 0 <= v <= 1 for v in value.pivot_uv):
            raise EditConflict("bounds")

    def _ratio(self, index):
        self.limits = replace(self.limits, ratio=self.ratio.itemData(index))
        self._validate()

    def _typed(self):
        self.dirty = True
        self.apply.setEnabled(self.can_edit() and not self.drag)

    def can_edit(self):
        return bool(self.viewer._frame and self.viewer._state == "ready" and self.viewer.tool != "compare"
                    and not self.busy and not self.session.pending)

    def _display(self):
        available = bool(self.draft and self.can_edit())
        for field in (*self.fields.values(), self.ratio, self.mx, self.my, self.reset, self.apply):
            field.setEnabled(available and (field is not self.apply or not self.invalid))
        if self.dirty:
            return
        d = self.draft
        if d is None:
            for e in self.fields.values():
                e.clear()
            return
        values = (*d.bounds, f"{d.rotation_deg:.6g}", ", ".join(f"{x:.6g}" for x in d.pivot_uv))
        for e, val in zip(self.fields.values(), values):
            e.setText(str(val))
            e.setCursorPosition(0)
        self.mx.setChecked(d.mirror_x)
        self.my.setChecked(d.mirror_y)

    def status(self):
        if self.busy:
            return tr(self, "media.cropBusy")
        if self.session.pending:
            return tr(self, "media.pending")
        if self.invalid:
            return self.invalid
        if not self.draft or not self.viewer._frame:
            return tr(self, "media.empty")
        x, y, w, h = self.draft.bounds
        sw, sh = self.viewer._frame.source_size
        return tr(self, "media.cropRemaining", r=sw-x-w, b=sh-y-h)

    def _error(self, exc):
        code = getattr(exc, "code", None)
        if code == "minimum":
            w, h = self.limits.minimum
            self.invalid = tr(self, "media.cropMinimum", w=w, h=h)
        else:
            self.invalid = tr(self, "media.cropMatrix" if code == "matrix" else "media.invalid")
        self.apply.setEnabled(False)
        self.viewer._foot.setText(self.invalid)

    def _validate(self):
        if not self.draft or not self.can_edit():
            return False
        try:
            fields = tuple(e.text() for e in self.fields.values())
            requested = tuple(map(int, fields[:4]))
            angle = float(fields[4])
            pivot = tuple(map(float, fields[5].split(",")))
            d = self.draft
            axis = None
            if requested[2] != d.bounds[2] and requested[3] == d.bounds[3]:
                axis = "x"
            if requested[3] != d.bounds[3] and requested[2] == d.bounds[2]:
                axis = "y"
            actual = self.limits.resolve(requested, self.viewer._frame.source_size, axis=axis)
            d = replace(d, bounds=actual, pivot_uv=pivot)
            d = d.around(rotate=angle-d.rotation_deg, flip_x=self.mx.isChecked() != d.mirror_x,
                         flip_y=self.my.isChecked() != d.mirror_y)
            self._preview(d)
            if actual != requested:
                self.viewer._foot.setText(tr(self, "media.cropAdjusted", before=requested, after=actual))
                return False
            return True
        except ValueError as e:
            self._error(e)
            return False

    def _edit(self):
        frame = self.viewer._frame
        return MediaEdit("transform", self.session.revision, (frame.clip_id or frame.source_id,),
                         self.base, self.draft, self.op,
                         {"frame": frame.identity, "constraints": self.limits})

    def _preview(self, value):
        self._check(value)
        self.invalid = self.dirty = False
        self.draft = value
        self.session.preview(self._edit())
        self._display()
        self._repaint()

    def _repaint(self):
        self.viewer._revision += 1
        self.viewer._refresh()
        if self.viewer.tool == "crop":
            self.viewer._foot.setText(self.status())

    def reset_draft(self):
        if self.can_edit():
            try:
                w, h = self.viewer._frame.source_size
                bounds = self.limits.resolve((0, 0, w, h), (w, h))
                self._preview(MediaTransform(bounds))
                return True
            except EditConflict as e:
                self._error(e)
        return False

    def submit(self):
        if not self.can_edit() or self.drag or not self.draft:
            return False
        if self.dirty and not self._validate():
            return False
        if self.invalid:
            return False
        try:
            self._check(self.draft)
        except EditConflict as exc:
            self._error(exc)
            return False
        if self.draft.equivalent(self.base):
            self.cancel()
            return False
        accepted = self.session.submit(self._edit())
        self._display()
        self.viewer._foot.setText(self.status())
        return accepted

    def cancel(self):
        self.session.cancel()
        self.drag = None
        self.invalid = self.dirty = False
        self.draft = self.base
        self.op = identity()
        self._display()
        self._repaint()

    @staticmethod
    def _handles(mapping, d):
        x, y, w, h = d.bounds

        def point(a, b):
            return QPointF(*mapping.project(x+w*a, y+h*b))

        handles = {k: point(a, b) for k, a, b in _CORNERS}
        width = hypot(*(handles["ne"]-handles["nw"]).toTuple())
        height = hypot(*(handles["se"]-handles["ne"]).toTuple())
        if min(width, height) >= 42:
            handles.update({k: point(a, b) for k, a, b in _SIDES})
            handles["pivot"] = point(*d.pivot_uv)
            direction = (handles["n"]-handles["s"])*(24/height)
            pos = handles["n"]+direction
            vw, vh = mapping.viewport
            if not QRectF(8, 8, vw-16, vh-16).contains(pos):
                pos = handles["n"]-direction
            handles["rotate"] = pos
        return handles

    def paint_layer(self, p, mapping):
        if self.viewer.tool != "crop" or not self.draft:
            return
        d = self.draft
        pts = self._handles(mapping, d)
        outline = QPolygonF([pts[key] for key, _, _ in _CORNERS])
        shade = QPainterPath()
        shade.addRect(QRectF(self.viewer.viewport().rect()))
        shade.addPolygon(outline)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(shade, overlay_color())
        for color, thickness in (("text.primary", 3), ("bg.base", 1.5)):
            p.setPen(QPen(ink(color), thickness))
            p.drawPolygon(outline)
        if "pivot" in pts:
            p.setPen(QPen(ink("bg.base", .76), 1))
            x, y, w, h = d.bounds
            for fraction in (1/3, 2/3):
                for a, b in (((x+fraction*w, y), (x+fraction*w, y+h)), ((x, y+fraction*h), (x+w, y+fraction*h))):
                    p.drawLine(QPointF(*mapping.project(*a)), QPointF(*mapping.project(*b)))
            pivot = pts["pivot"]
            for color, thickness in (("text.primary", 3), ("bg.base", 1.5)):
                p.setPen(QPen(ink(color), thickness))
                p.drawEllipse(pivot, 6, 6)
                p.drawLine(pivot-QPointF(10, 0), pivot+QPointF(10, 0))
                p.drawLine(pivot-QPointF(0, 10), pivot+QPointF(0, 10))
                p.drawLine(pts["n"], pts["rotate"])
        p.setBrush(ink("bg.base"))
        p.setPen(QPen(ink("text.primary"), 1))
        for key, pos in pts.items():
            if key == "rotate":
                p.drawEllipse(pos, 5, 5)
            elif key != "pivot":
                p.drawRect(QRectF(pos.x()-4, pos.y()-4, 8, 8))

    def cancel_drag(self):
        """映射或采样目标失效时回到本次按下前的位置，不丢失先前的数值草稿。"""
        if not self.drag:
            return
        self.draft = self.drag[1]
        self.drag = None
        self.invalid = self.dirty = False
        self.op = identity()
        self.session.cancel()
        self._display()
        self._repaint()

    def handle_input(self, obj, event):
        typ = event.type()
        if typ in (QEvent.Hide, QEvent.WindowDeactivate, QEvent.FocusOut, QEvent.UngrabMouse):
            self.cancel_drag()
        if not self.draft or not self.can_edit():
            return False
        if typ == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if not self.viewer._ready() or self.invalid or self.dirty:
                return True
            point = event.position()
            mapping = self.viewer._shown
            handles = self._handles(mapping, self.draft)
            radius = edge_radius(obj, 10)
            dist, name = min((hypot(*(point-pos).toTuple()), k) for k, pos in handles.items())
            hit = name if dist <= radius else None
            x, y, w, h = self.draft.bounds
            a, b = mapping.source_at(*point.toTuple())
            if hit or (x <= a < x+w and y <= b < y+h):
                self.drag = hit or "move", self.draft, mapping, point
                obj.setFocus(Qt.MouseFocusReason)
            return True
        if typ == QEvent.MouseMove and not self.drag:
            return True
        if self.drag and typ in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            if typ == QEvent.MouseButtonRelease and event.button() != Qt.LeftButton:
                return True
            key, d, mapping, start = self.drag
            pos = event.position()
            u, v = mapping.source_at(*pos.toTuple())
            a, b = mapping.source_at(*start.toTuple())
            x, y, w, h = d.bounds
            size = mapping.frame.source_size
            try:
                if key == "move":
                    edited = d.reposition(u-a, v-b, size, self.limits)
                elif key == "pivot":
                    uv = (d.pivot_uv[0]+(u-a)/w, d.pivot_uv[1]+(v-b)/h)
                    if self.limits.limit_pivot:
                        uv = tuple(min(1, max(0, value)) for value in uv)
                    edited = replace(d, pivot_uv=uv)
                elif key == "rotate":
                    center = QPointF(*mapping.project(*d.pivot))
                    left, right = start-center, pos-center
                    angle = degrees(atan2(right.y(), right.x())-atan2(left.y(), left.x()))
                    edited = d.around(rotate=angle)
                else:
                    px = x+(w if "e" in key else 0)+u-a
                    py = y+(h if "s" in key else 0)+v-b
                    edited = d.resize(key, (px, py), size, self.limits)
                self._preview(edited)
            except EditConflict as exc:
                self._error(exc)
            if typ == QEvent.MouseButtonRelease:
                self.drag = None
            return True
        return False
