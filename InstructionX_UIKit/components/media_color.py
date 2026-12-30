# -*- coding: utf-8 -*-
"""调色面板。与独立检视器共用源帧和处理版本，无内置解码、查表文件或快捷键。"""

from dataclasses import replace

from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QPen
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow, responsive_body
from ..media._surface import ink
from ..media.edits import EditSession, MediaEdit, identity
from ..media.grading import ColorContext, ColorLut, ColorWheel, GradeLayer, GradePreview, GradeStack, LutRequest, TonePoint
from ..media.scopes import AnalysisKey, ScopeFrame
from ..media.sequence import EditConflict
from ..theme import T, set_font
from ._media_wheels import ToneCurve, Wheels
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .media_video import VideoViewer
from .segmented import SegmentedControl
from .slider import Slider
from .spin_box import DoubleSpinBox


def _row(layout, *children):
    row = QHBoxLayout()
    row.setSpacing(T("layout.inline.gap"))
    for child in children:
        row.addWidget(child)
    layout.addLayout(row)
    return row


class ColorInspector(QWidget):
    """按层处理校正请求。原片、处理结果、对照与按住旁路均不更改宿主版本。"""

    grade_previewed = Signal(object)
    grade_requested = Signal(object)
    lut_requested = Signal(object)
    preview_changed = Signal(object)
    scope_requested = Signal(object)
    edit_rejected = Signal(object, str)
    cancelled = Signal(object)
    _params = (("gradeEv", "exposure_ev", -200, 200), ("gradeContrast", "contrast", 0, 200),
               ("gradeSaturation", "saturation", 0, 200), ("gradeMix", "mix", 0, 100),
               ("gradeLutMix", "lut_mix", 0, 100))

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._session = EditSession(self)
        self._session.previewed.connect(self.grade_previewed)
        self._session.requested.connect(self.grade_requested)
        self._session.rejected.connect(self.edit_rejected)
        self._session.cancelled.connect(self.cancelled)
        self._context, self._stack = ColorContext(), GradeStack()
        self._band, self._mode = 1, 1
        self._point = self._draft = self._lut_request = self._key = self._scope = None
        self._presets = ()
        self._held, self._refreshing, self._bad = False, False, False
        self._frame = None
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(T("layout.gutter"))
        title = QLabel(self)
        set_font(title, "title.sm", "semibold")
        bind_text(title, "media.gradeTitle")
        self._picker = ComboBox(parent=self)
        self._on = CheckBox(parent=self)
        bind_text(self._picker, "media.gradeLayer", "accessibleName")
        bind_text(self._on, "media.gradeOn")
        self._modes = SegmentedControl(parent=self)
        bind_text(self._modes, "media.viewMode", "accessibleName")
        self._hold = Button(parent=self)
        bind_text(self._hold, "media.gradeHold")
        self._hold.pressed.connect(self._press)
        self._hold.released.connect(self._release)
        self._hold.installEventFilter(self)
        toolbar = ToolRow(self)
        column.addWidget(toolbar)
        toolbar.addWidget(title)
        toolbar.addWidget(self._picker, 1)
        for widget in (self._on, self._hold, self._modes):
            toolbar.addWidget(widget)
        self._body = responsive_body(column)
        left, right = QVBoxLayout(), QVBoxLayout()
        for block in (left, right):
            block.setSpacing(T("layout.inline.gap"))
            self._body.addLayout(block, 1)
        self._viewer = VideoViewer(self, controls=False, backend=backend if backend != "canvas" else "auto")
        self._viewer.setMinimumHeight(148)
        self._viewer.add_layer(self._label)
        left.addWidget(self._viewer, 1)
        self._sliders, self._numbers = {}, {}
        grid = QGridLayout()
        grid.setSpacing(T("layout.inline.gap"))
        for i, (key, attr, lo, hi) in enumerate(self._params):
            label = QLabel(self)
            b = Slider(minimum=lo, maximum=hi, parent=self)
            ev = attr == "exposure_ev"
            d = DoubleSpinBox(lo/100 if ev else lo, hi/100 if ev else hi, step=.05 if ev else 1,
                              decimals=2 if ev else 0, suffix=" EV" if ev else " %", parent=self)
            d.setKeyboardTracking(False)
            bind_text(label, "media."+key)
            bind_text(b, "media."+key, "accessibleName")
            bind_text(d, "media."+key, "accessibleName")
            label.setBuddy(d)
            self._sliders[attr], self._numbers[attr] = b, d
            b.valueChanged.connect(self._slide)
            b.sliderReleased.connect(self.commit_edit)
            d.editingFinished.connect(self._input)
            for j, w in enumerate((label, b, d)):
                grid.addWidget(w, i, j)
        grid.setColumnStretch(1, 1)
        left.addLayout(grid)
        self._lut = ComboBox(parent=self)
        self._reset = Button(parent=self)
        bind_text(self._lut, "media.gradeLut", "accessibleName")
        bind_text(self._reset, "media.gradeReset")
        _row(left, self._lut, self._reset).setStretch(0, 1)
        layer_backend = "auto" if backend == "rhi" else backend
        self._wheels = Wheels(self, layer_backend)
        self._bands = SegmentedControl(parent=self)
        bind_text(self._wheels, "media.gradeBand", "accessibleName")
        bind_text(self._bands, "media.gradeBand", "accessibleName")
        self._reset_one = Button(parent=self)
        bind_text(self._reset_one, "media.gradeResetWheel")
        right.addWidget(self._wheels, 1)
        _row(right, self._bands, self._reset_one).setStretch(0, 1)
        self._polar = []
        for name, lo, hi, suffix in (("gradeHue", 0, 360, "°"), ("gradeAmount", 0, 100, " %"),
                                     ("gradeLift", -1, 1, "")):
            spin = DoubleSpinBox(lo, hi, step=1 if suffix else .01, decimals=1 if suffix else 3,
                                 suffix=suffix, parent=self)
            spin.setKeyboardTracking(False)
            spin.editingFinished.connect(self._wheel_input)
            bind_text(spin, "media."+name, "accessibleName")
            bind_text(spin, "media."+name, "toolTip")
            self._polar.append(spin)
        _row(right, *self._polar)
        curve = QHBoxLayout()
        right.addLayout(curve, 1)
        self._curve = ToneCurve(self, layer_backend)
        bind_text(self._curve, "media.gradeCurve", "accessibleName")
        curve.addWidget(self._curve, 1)
        controls = QVBoxLayout()
        curve.addLayout(controls)
        self._points = ComboBox(parent=self)
        self._points.setMinimumWidth(94)
        bind_text(self._points, "media.gradePoint", "accessibleName")
        controls.addWidget(self._points)
        self._coords = []
        for key in ("gradeInput", "gradeOutput"):
            spin = DoubleSpinBox(0, 100, step=1, decimals=2, suffix=" %", parent=self)
            spin.setKeyboardTracking(False)
            bind_text(spin, "media."+key, "accessibleName")
            label = QLabel(self)
            bind_text(label, "media."+key)
            label.setBuddy(spin)
            spin.editingFinished.connect(self._point_input)
            _row(controls, label, spin)
            self._coords.append(spin)
        self._remove, self._add = Button(parent=self), Button(parent=self)
        bind_text(self._remove, "media.remove")
        bind_text(self._add, "media.gradeAdd")
        _row(controls, self._add, self._remove)
        self._status = QLabel(self)
        self._status.setTextFormat(Qt.PlainText)
        self._status.setWordWrap(True)
        set_font(self._status, "sm")
        column.addWidget(self._status)
        self._picker.activated.connect(self._switch)
        self._points.activated.connect(self._select_point)
        self._on.clicked.connect(self._toggle)
        self._bands.currentChanged.connect(self._select_band)
        self._modes.currentChanged.connect(self._set_mode)
        self._reset.clicked.connect(self.reset_layer)
        self._reset_one.clicked.connect(self._reset_band)
        self._remove.clicked.connect(self._delete_point)
        self._add.clicked.connect(self._new_point)
        self._lut.activated.connect(self._choose)
        watch(self)
        self._retranslate()

    def _retranslate(self):
        self._points.clear()
        self._modes.set_items([tr(self, "media."+k) for k in ("gradeRaw", "gradeResult", "gradeCompare")], emit=False)
        self._modes.set_current(self._mode, animate=False, emit=False)
        self._bands.set_items([tr(self, "media."+k) for k in Wheels.keys], emit=False)
        self._bands.set_current(self._band, animate=False, emit=False)
        self._refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        direction = QBoxLayout.TopToBottom if self.width() < 748 else QBoxLayout.LeftToRight
        if self._body.direction() != direction:
            self._body.setDirection(direction)
            self._body.parentWidget().updateGeometry()

    def viewer(self):
        return self._viewer

    def set_frame(self, frame):
        if not self._viewer.set_frame(frame):
            return False
        self._frame = self._viewer._frame
        self._scope = self._key = None
        self._status_text()
        return True

    def set_color_context(self, context):
        if not isinstance(context, ColorContext):
            raise TypeError("需要 ColorContext")
        self._context, self._lut_request = context, None
        self.cancel_edit()

    def set_grade(self, grade, *, operation_id=None, reset=False):
        if not isinstance(grade, GradeStack):
            raise TypeError("需要 GradeStack")
        if not self._session.sync(grade.version, operation_id=operation_id, reset=reset):
            return False
        current = self.active_layer()
        self._stack, self._draft, self._lut_request = grade, None, None
        self._wheels.drag = self._curve.drag = None
        self._bad = False
        self._picker.clear()
        for g in grade.layers:
            self._picker.addItem(g.label or g.id, g.id)
        index = self._picker.findData(current.id) if current and not reset else -1
        self._picker.setCurrentIndex(max(0, index))
        self._refresh()
        return True

    def grade(self):
        return self._stack

    def active_layer(self):
        i = self._picker.currentIndex()
        return self._stack.layers[i] if 0 <= i < len(self._stack.layers) else None

    def draft_layer(self):
        return self._draft.after.layers[self._picker.currentIndex()] if self._draft else self.active_layer()

    def _editable(self):
        layer = self.active_layer()
        return bool(layer and not layer.locked and not self._session.pending)

    def _switch(self):
        self._point = self._lut_request = None
        self.cancel_edit()

    def _refresh(self):
        self._refreshing = True
        try:
            active = self.draft_layer()
            edit = self._editable()
            for widget in (self._on, self._lut, self._reset, self._reset_one, self._add, self._wheels, self._curve,
                           *self._polar, *self._sliders.values(), *self._numbers.values()):
                widget.setEnabled(edit)
            self._on.setChecked(bool(active and active.enabled))
            if active:
                for _, attr, _, _ in self._params:
                    value = getattr(active, attr)
                    self._sliders[attr].setValue(round(value*100))
                    self._numbers[attr].setValue(value if attr == "exposure_ev" else value*100)
            self._refresh_lut()
            self._refresh_wheel()
            self._refresh_point()
            self._display()
        finally:
            self._refreshing = False

    def _refresh_lut(self):
        layer = self.draft_layer()
        self._lut.clear()
        self._lut.addItem(tr(self, "media.gradeOff"), "")
        for p in self._presets:
            self._lut.addItem(f"{p.title}  ·  {p.input_space} → {p.output_space}", p.id)
        if layer and layer.lut_id:
            if self._lut.findData(layer.lut_id) == -1:
                self._lut.addItem(layer.lut_id, layer.lut_id)
            self._lut.setCurrentIndex(self._lut.findData(layer.lut_id))
        self._lut.setToolTip(self._lut.currentText())

    def _select_band(self, i):
        self._band = i
        self._bands.set_current(i, animate=False, emit=False)
        self._refresh_wheel()

    def _refresh_wheel(self):
        layer = self.draft_layer()
        if layer:
            wheel = layer.wheels[self._band]
            for w, value in zip(self._polar, (wheel.direction, wheel.amount*100, wheel.lift)):
                w.setValue(value)
        self._wheels.redraw()

    def _select_point(self, i):
        self._point = self._points.itemData(i)
        self._refresh_point()

    def _refresh_point(self):
        layer = self.draft_layer()
        pts = layer.points if layer else ()
        if tuple(self._points.itemData(i) for i in range(self._points.count())) != tuple(p.id for p in pts):
            self._points.clear()
            for i, p in enumerate(pts):
                self._points.addItem(f"{tr(self, 'media.gradePoint')} {i+1:02d}", p.id)
        if pts:
            idx = next((i for i, p in enumerate(pts) if p.id == self._point), len(pts)//2)
            point = pts[idx]
            self._point = point.id
            self._points.setCurrentIndex(idx)
            for field, n in zip(self._coords, (point.x, point.y)):
                field.setValue(n*100)
        movable = bool(pts and self._editable() and self._point not in (pts[0].id, pts[-1].id))
        self._remove.setEnabled(movable)
        self._coords[0].setEnabled(movable)
        self._coords[1].setEnabled(self._editable())
        self._curve.redraw()

    def grade_preview(self):
        """返回当前画面的不可变参数快照，包括拖动草稿、显示转换和临时旁路。"""
        stack = self._draft.after if self._draft else self._stack
        return GradePreview(stack, self._context, self._held or self._mode == 0, .5 if self._mode == 2 else 0)

    def _display(self, *, notify=False):
        preview = self.grade_preview()
        self._viewer.set_grade_preview(preview)
        self._viewer.viewport().update()
        self._sync_scope()
        self._status_text()
        if notify:
            self.preview_changed.emit(preview)

    def _status_text(self):
        c = self._context
        parts = [tr(self, "media.gradeVersion", version=self._stack.version),
                 c.input_space, c.working_space, c.display_space, c.transfer, c.signal_range]
        if not c.supported:
            parts.append(tr(self, "media.gradeSpace"))
        if not c.calibrated:
            parts.append(tr(self, "media.gradeUnknown"))
        if self._stack.unresolved(c):
            parts.append(tr(self, "media.gradeMissing"))
        if self._session.pending or self._lut_request:
            parts.append(tr(self, "media.pending"))
        if self._key and not self._scope:
            parts.append(tr(self, "media.gradeStale"))
        if self._held or not self._mode:
            parts.append(tr(self, "media.gradeBypass"))
        self._status.setText("  ·  ".join(dict.fromkeys(filter(None, parts))))

    def _label(self, painter, mapping):
        bypass = self._held or not self._mode
        sides = ("gradeRaw", "gradeResult") if self._mode == 2 and not bypass else (
            "gradeRaw" if bypass else "gradeResult",)
        for i, key in enumerate(sides):
            text = tr(self, "media."+key)
            width = painter.fontMetrics().horizontalAdvance(text)+22
            rect = QRectF(mapping.viewport[0]-width-10 if i else 10, 10, width, 24)
            painter.setBrush(ink("text.primary", .86))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(rect, 4, 4)
            painter.setPen(ink("bg.base"))
            painter.drawText(rect, Qt.AlignCenter, text)
        if len(sides) == 2:
            x = round(mapping.project(mapping.frame.source_size[0]/2, 0)[0])
            painter.setPen(QPen(ink("bg.base"), 2))
            painter.drawLine(x, 0, x, mapping.viewport[1])

    def _set_mode(self, mode):
        self._mode = mode
        self._display(notify=True)

    def _press(self):
        self._held = True
        self._display(notify=True)

    def _release(self):
        if self._held:
            self._held = False
            self._display(notify=True)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Hide, QEvent.FocusOut, QEvent.UngrabMouse, QEvent.WindowDeactivate):
            if obj is self._hold:
                self._release()
        return False

    def set_view_mode(self, mode):
        """source、graded、compare 为显示状态，静默设置不发送编辑请求。"""
        self._mode = ("source", "graded", "compare").index(mode)
        self._modes.set_current(self._mode, animate=False, emit=False)
        self._display()

    def _publish(self, layer, change, *, preview=False):
        if not self._editable() or self._refreshing:
            return False
        if self._draft and self._draft.kind != change:
            self.cancel_edit()
        self._bad = False
        op = self._draft.operation_id if self._draft else identity()
        count = self._draft.context["draft"]+1 if self._draft else 1
        self._draft = MediaEdit(change, self._stack.version, (layer.id,), self._stack, self._stack.update(layer),
                                op, {"draft": count, "context": self._context})
        if not preview:
            return self.commit_edit()
        self._session.preview(self._draft)
        self._display()
        if change == "wheel":
            self._refresh_wheel()
        if change == "curve":
            self._refresh_point()
        return True

    def commit_edit(self):
        if self._bad:
            message = self._status.text()
            self.cancel_edit()
            self._status.setText(message)
            return False
        if not self._draft:
            return False
        edit, self._draft = self._draft, None
        if edit.after == edit.before:
            self.cancel_edit()
            return False
        accepted = self._session.submit(edit)
        self._refresh()
        return accepted

    def cancel_edit(self):
        self._wheels.drag = self._curve.drag = None
        self._session.cancel()
        self._draft = None
        self._bad = False
        self._refresh()

    def reject_edit(self, operation_id, reason):
        if not self._session.reject(operation_id, reason):
            return False
        self.cancel_edit()
        self._status.setText(str(reason))
        return True

    def _slide(self, value):
        if self._refreshing or not self._editable():
            return
        widget = self.sender()
        name = next(k for k, slider in self._sliders.items() if widget is slider)
        self._numbers[name].setValue(value/100 if name == "exposure_ev" else value)
        self._publish(replace(self.active_layer(), **{name: value/100}), name, preview=widget.isSliderDown())

    def _input(self):
        if self._refreshing or not self._editable():
            return
        widget = self.sender()
        name = next(k for k, spin in self._numbers.items() if widget is spin)
        value = widget.value() if name == "exposure_ev" else widget.value()/100
        self._publish(replace(self.active_layer(), **{name: value}), name)

    def _wheel_input(self):
        if self._refreshing or not self._editable():
            return
        hue, amount, lift = (s.value() for s in self._polar)
        wheel = ColorWheel.polar(hue, amount/100, lift)
        self._publish(self.active_layer().wheel(self._band, wheel), "wheel")

    def _toggle(self, enabled):
        if self._editable():
            self._publish(replace(self.active_layer(), enabled=enabled), "enabled")

    def _reset_band(self):
        if self._editable():
            self._publish(self.active_layer().wheel(self._band, ColorWheel()), "wheel")

    def reset_layer(self):
        if self._editable():
            g = self.active_layer()
            self._publish(GradeLayer(g.id, g.label, enabled=g.enabled), "reset")

    def _point_input(self):
        if self._refreshing or not self._editable():
            return
        x, y = (w.value()/100 for w in self._coords)
        try:
            self._publish(self.active_layer().point(self._point, x, y), "curve")
        except EditConflict:
            self._error_point(x)
            self._refresh_point()

    def _error_point(self, x):
        layer = self.active_layer()
        pts = layer.points
        index = next((i for i, p in enumerate(pts) if p.id == self._point), 0)
        self._bad = True
        self._status.setText(tr(self, "media.gradeOrder", point=index+1,
                                low=f"{pts[max(0, index-1)].x:.4g}", high=f"{pts[min(len(pts)-1, index+1)].x:.4g}"))

    def _new_point(self):
        if self._editable():
            g = self.active_layer()
            a, b = max(zip(g.points, g.points[1:]), key=lambda pair: pair[1].x-pair[0].x)
            self._point = identity()
            point = TonePoint(self._point, (a.x+b.x)/2, (a.y+b.y)/2)
            self._publish(replace(g, points=tuple(sorted((*g.points, point), key=lambda p: p.x))), "curve")

    def _delete_point(self):
        if self._editable():
            g = self.active_layer()
            self._publish(replace(g, points=tuple(p for p in g.points if p.id != self._point)), "curve")

    def set_lut_presets(self, presets):
        presets = tuple(presets)
        if len({p.id for p in presets}) != len(presets):
            raise ValueError("查找表 ID 重复")
        self._presets, self._lut_request = presets, None
        self._refresh_lut()

    def _choose(self, i):
        self.request_lut(self._lut.itemData(i))

    def request_lut(self, key):
        if not self._editable():
            return None
        g = self.active_layer()
        self._lut_request = None
        if not key:
            self._publish(replace(g, lut=None, lut_id=""), "lut")
            return None
        preset = next((p for p in self._presets if p.id == key), None)
        if not preset or not self._context.working_space or not (
                preset.input_space == self._context.working_space == preset.output_space):
            self._refresh_lut()
            self._status.setText(tr(self, "media.gradeFail"))
            return None
        request = self._lut_request = LutRequest(preset, g.id, self._context, self._stack.version)
        self._status_text()
        self.lut_requested.emit(request)
        return request

    def set_lut(self, request, values, *, error=None):
        if not request or self._lut_request != request or not self._editable():
            return False
        self._lut_request = None
        try:
            if error:
                raise ValueError
            lut = ColorLut(request.preset, values)
        except (ValueError, TypeError):
            self._refresh_lut()
            self._status.setText(str(error) if error else tr(self, "media.gradeFail"))
            return False
        return self._publish(replace(self.active_layer(), lut=lut, lut_id=lut.preset.id), "lut")

    def _sync_scope(self):
        if self._key is not None:
            self.set_scope_target(self._key)

    def scope_target(self):
        """获得与当前预览一致的分析请求。对比模式分析处理侧的整幅画面。"""
        return self._key

    def set_scope_target(self, key):
        """关联采样区域和量程。帧、草稿序号、处理版本、颜色上下文与旁路共同决定结果身份。"""
        if key is not None:
            if not isinstance(key, AnalysisKey):
                raise TypeError("需要 AnalysisKey")
            if not self._frame or self._frame.identity != key.identity or self._frame.source_size != key.size:
                return False
            bypass = self._held or self._mode == 0
            draft = None if bypass else self._draft
            key = replace(key, grade_version=self._stack.version, bypass=bypass,
                          color_version=self._context.version, draft_id=draft.operation_id if draft else "",
                          draft_version=draft.context["draft"] if draft else 0)
        if self._key != key:
            self._key, self._scope = key, None
            self._status_text()
            if key is not None:
                self.scope_requested.emit(key)
        return True

    def set_scope_data(self, frame):
        if not self._key or not isinstance(frame, ScopeFrame) or frame.key != self._key:
            return False
        self._scope = frame
        self._status_text()
        return True
