# -*- coding: utf-8 -*-
"""媒体属性视图。宿主负责选区、项目版本和编辑回执。"""

from math import isfinite

from PySide6.QtCore import QEvent, QPoint, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media.edits import EditSession, MediaEdit, identity
from ..media.parameters import ClipParameter
from ..theme import T, set_font
from .button import Button
from .combo_box import ComboBox
from .property_grid import PropertyEditorSpec, PropertyEntry, PropertyGrid
from .segmented import SegmentedControl
from .spin_box import DoubleSpinBox


class ClipInspector(QWidget):
    """由字段定义驱动的检查器。绝对赋值与相对增量都只提交当前属性。"""

    parameter_selected = Signal(str)
    parameter_previewed = Signal(object)
    parameter_requested = Signal(object)
    key_requested = Signal(object)
    edit_rejected = Signal(object, str)
    cancelled = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._schema, self._values, self._limits = {}, {}, {}
        self._selection = self._locked = ()
        self._primary = self._selection_id = self._drag = None
        self._context = {}
        self._groups = ()
        self._session = EditSession(self)
        self._session.previewed.connect(self.parameter_previewed)
        self._session.cancelled.connect(self.cancelled)
        self._session.requested.connect(self._publish)
        self._session.rejected.connect(self.edit_rejected)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(T("layout.inline.gap"))
        self._field = ComboBox(parent=self)
        bind_text(self._field, "media.parameter", "accessibleName")
        self._groups_view = SegmentedControl(parent=self)
        self._groups_view.hide()
        bind_text(self._groups_view, "media.fieldGroup", "accessibleName")
        self._groups_view.currentChanged.connect(self._change_group)
        layout.addWidget(self._groups_view)
        self._grid = PropertyGrid(parent=self)
        self._grid.setMinimumHeight(T("layout.control.h.md")*4)
        self._grid.horizontalHeader().resizeSection(1, T("layout.control.h.lg")*4)
        self._grid.property_changed.connect(self._changed)
        self._grid.clicked.connect(self._pick)
        self._grid.doubleClicked.connect(self._focus_value)
        self._grid.viewport().installEventFilter(self)
        self._mode = SegmentedControl(parent=self)
        bind_text(self._mode, "media.editMode", "accessibleName")
        self._value = DoubleSpinBox(-1e12, 1e12, decimals=4, parent=self)
        self._value.setKeyboardTracking(False)
        bind_text(self._value, "media.value", "accessibleName")
        self._apply = Button(variant="primary", parent=self)
        self._reset = Button(parent=self)
        self._key = Button(parent=self)
        self._menu = QMenu(self)
        self._update_key = self._menu.addAction("")
        self._remove_key = self._menu.addAction("")
        self._menu.triggered.connect(self._key_menu)
        bind_text(self._apply, "media.apply")
        bind_text(self._reset, "media.default")
        self._status = QLabel(self)
        self._status.setTextFormat(Qt.PlainText)
        self._status.setWordWrap(True)
        set_font(self._status, "sm")
        layout.addWidget(self._grid, 1)
        layout.addWidget(self._field)
        layout.addWidget(self._mode)
        for children in ((self._value, self._apply), (self._reset, self._key)):
            line = QHBoxLayout()
            line.setSpacing(T("layout.inline.gap"))
            for child in children:
                line.addWidget(child)
            layout.addLayout(line)
        layout.addWidget(self._status)
        self._field.currentIndexChanged.connect(self._refresh)
        self._field.activated.connect(self._selected)
        self._mode.currentChanged.connect(self._refresh)
        self._apply.clicked.connect(self._confirm)
        self._reset.clicked.connect(self._restore)
        self._key.clicked.connect(self._animate)
        watch(self)
        self._retranslate()

    def _retranslate(self):
        index = self._mode.current()
        self._mode.set_items([tr(self, "media.value"), tr(self, "media.delta")], emit=False)
        self._mode.set_current(max(index, 0), animate=False, emit=False)
        self._update_key.setText(tr(self, "media.keyUpdate"))
        self._remove_key.setText(tr(self, "media.keyRemove"))
        self._set_groups()
        self._rebuild()

    def set_schema(self, fields):
        """传入 ClipParameter 序列。字段及显示顺序由调用方决定。"""
        fields = tuple(fields)
        if any(not isinstance(f, ClipParameter) for f in fields) or len({f.path for f in fields}) != len(fields):
            raise ValueError("字段标识冲突")
        self.cancel_edit()
        self._schema = {f.path: f for f in fields}
        self._groups = tuple(dict.fromkeys(f.group for f in fields))
        self._groups_view.setVisible(len(self._groups) > 1)
        self._context = {}
        self._set_groups()
        self._rebuild()

    def _set_groups(self):
        current = self._schema.get(self._field.currentData())
        self._groups_view.set_items([g or tr(self, "media.otherFields") for g in self._groups], emit=False)
        if current:
            self._groups_view.set_current(self._groups.index(current.group), animate=False, emit=False)
        self._fill_fields()

    def _fields(self):
        if self._groups:
            group = self._groups[self._groups_view.current()]
            return tuple(f for f in self._schema.values() if f.group == group)
        return ()

    def _fill_fields(self):
        path = self._field.currentData()
        with QSignalBlocker(self._field):
            self._field.clear()
            for field in self._fields():
                self._field.addItem(field.label, field.path)
            if path in self._schema and self._field.findData(path) >= 0:
                self._field.setCurrentIndex(self._field.findData(path))

    def _change_group(self):
        self.cancel_edit()
        self._fill_fields()
        self._rebuild()
        self._selected()

    def parameter(self):
        """当前属性路径。未配置字段时返回 None。"""
        return self._field.currentData()

    def select_parameter(self, path, *, notify=False):
        """按路径切换当前分组和属性。程序选择默认不发用户信号。"""
        if path not in self._schema:
            return False
        index = self._groups.index(self._schema[path].group)
        if self._groups_view.current() != index:
            self.cancel_edit()
            self._groups_view.set_current(index, animate=False, emit=False)
            self._fill_fields()
            self._rebuild()
        self._field.setCurrentIndex(self._field.findData(path))
        if notify:
            self._selected()
        return True

    def _selected(self):
        if self.parameter() is not None:
            self.parameter_selected.emit(self.parameter())

    def set_selection(self, ids, *, primary=None, selection_id=None):
        ids = tuple(dict.fromkeys(ids))
        if primary is not None and primary not in ids:
            raise ValueError("主对象必须在选区内")
        self.cancel_edit()
        self._selection = ids
        self._selection_id = selection_id if selection_id is not None else identity()
        self._primary = primary if primary is not None else next(iter(ids), None)
        self._context = {}
        self._session.sync(self._session.revision, reset=True)
        self._rebuild()

    def set_values(self, values, *, revision, operation_id=None, locked=(), limits=None, reset=False):
        """按实例 ID 接收属性映射。limits 是可选的逐对象范围表。"""
        if not self._session.sync(revision, operation_id=operation_id, reset=reset):
            return False
        self._values = {k: dict(row) for k, row in values.items()}
        self._locked = frozenset(locked)
        self._limits = limits or {}
        self._drag = None
        self._rebuild()
        return True

    def set_key_context(self, *, time, domain="local", segment_id=None, keys=None, ambiguous=False):
        self._menu.close()
        self._context = dict(time=time, domain=domain, segment_id=segment_id,
                             keys=dict(keys or {}), ambiguous=ambiguous)
        self._refresh()

    def values_for(self, path):
        return tuple(self._values.get(k, {}).get(path) for k in self._selection)

    def _bounds(self, field):
        lo = -1e12 if field.minimum is None else field.minimum
        hi = 1e12 if field.maximum is None else field.maximum
        for key in self._selection:
            a, b = self._limits.get(key, {}).get(field.path, (lo, hi))
            lo, hi = max(lo, a), min(hi, b)
        return lo, hi

    def _editable(self, f):
        return (not f.read_only and self._selection and not self._session.pending
                and not any(k in self._locked for k in self._selection))

    def _rebuild(self):
        entries = []
        for f in self._fields() if self._selection else ():
            values = self.values_for(f.path)
            value = values[0]
            mixed = any(other != value for other in values)
            if mixed:
                value = tr(self, "media.mixed")
            lo, hi = self._bounds(f)
            spec = PropertyEditorSpec(f.kind, dict(minimum=lo, maximum=hi, choices=f.choices, single_step=f.step))
            label = f.label + (f"  ({f.unit})" if f.unit else "")
            editable = self._editable(f) and lo <= hi and not (mixed and f.kind in ("number", "integer"))
            group = f.group if len(self._groups) == 1 else ""
            entries.append(PropertyEntry(f.path, label, value, group, bool(editable), spec))
        self._grid.set_entries(entries)
        self._grid.set_empty_text(tr(self, "media.chooseClip"))
        self._refresh()

    def _refresh(self, *_):
        path = self._field.currentData()
        field = self._schema.get(path)
        active = bool(field and self._editable(field))
        numeric = bool(field and field.kind in ("number", "integer"))
        self._reset.setEnabled(bool(active and field.default is not None))
        self._key.setEnabled(bool(active and field.animatable and self._context
                                  and not self._context["ambiguous"]))
        has_key = path in self._context.get("keys", {})
        action = tr(self, "media.keyOptions" if has_key else "media.key")
        self._key.setText(("◆  " if has_key else "◇  ")+action)
        self._key.setAccessibleName(action)
        self._key.setVisible(any(f.animatable for f in self._fields()))
        for i, f in enumerate(self._fields()):
            has = f.path in self._context.get("keys", {})
            prefix = ("◆  " if has else "◇  ") if f.animatable else ""
            self._field.setItemText(i, prefix+f.label)
        self._mode.setEnabled(active and numeric)
        self._field.setEnabled(bool(self._selection and field))
        self._value.setEnabled(active and numeric)
        self._apply.setEnabled(active and numeric)
        self._status.clear()
        if self._session.pending:
            self._status.setText(tr(self, "media.pending"))
        elif not self._selection:
            self._status.setText(tr(self, "media.chooseClip"))
        elif field and not active:
            locked = ", ".join(str(k) for k in self._selection if k in self._locked)
            self._status.setText(tr(self, "media.lockedItems", ids=locked) if locked else tr(self, "media.readonly"))
        elif field and field.animatable and self._context.get("ambiguous"):
            self._status.setText(tr(self, "media.keyAmbiguous"))
        if field and numeric and self._selection:
            values = self.values_for(path)
            lo, hi = self._bounds(field)
            if lo > hi and not self._mode.current():
                self._apply.setEnabled(False)
                self._status.setText(tr(self, "media.conflict"))
            self._value.setSuffix(field.unit)
            self._value.setSingleStep(field.step)
            initial = values[self._selection.index(self._primary)]
            self._value.setValue(0 if self._mode.current() or initial is None else initial)
        else:
            self._value.setSuffix("")
            self._value.clear()

    def _pick(self, index):
        if 0 <= index.row() < self._field.count():
            self._field.setCurrentIndex(index.row())
            self._selected()

    def _focus_value(self, index):
        self._pick(index)
        if self._value.isEnabled() and not self._grid.entries()[index.row()].editable:
            self._value.setFocus()
            self._value.selectAll()

    def _changed(self, path, value):
        self.request_parameter(path, value)
        self._rebuild()

    def _confirm(self):
        self.request_parameter(self._field.currentData(), self._value.value(),
                               mode="delta" if self._mode.current() else "absolute")

    def _restore(self):
        path = self._field.currentData()
        self.request_parameter(path, self._schema[path].default)

    def _animate(self):
        path = self._field.currentData()
        if path in self._context.get("keys", {}):
            self._menu.popup(self._key.mapToGlobal(QPoint(0, self._key.height())))
        else:
            self.request_key(path)

    def _key_menu(self, action):
        if self._key.isEnabled():
            self.request_key(self.parameter(), action="remove" if action == self._remove_key else "update")

    def _publish(self, edit):
        self._refresh()
        if edit.kind == "key":
            self.key_requested.emit(edit)
        else:
            self.parameter_requested.emit(edit)

    def request_parameter(self, path, value, *, mode="absolute", preview=False):
        """对当前选区请求统一赋值或逐对象增量修改，任一目标无效则不提交。"""
        f = self._schema[path]
        if mode not in ("absolute", "delta") or not self._editable(f):
            return False
        before = self.values_for(path)
        after, failed = [], []
        for target, previous in zip(self._selection, before):
            if mode == "delta":
                if not isinstance(previous, (int, float)) or not isinstance(value, (int, float)):
                    return False
                result = previous+value
            else:
                result = value
            limit = self._limits.get(target, {}).get(path)
            if not f.validate(result) or (limit and not limit[0] <= result <= limit[1]):
                failed.append(str(target))
                continue
            after.append(int(result) if f.kind == "integer" else result)
        if failed:
            self._session.cancel()
            self._status.setText(tr(self, "media.rangeItems", ids=", ".join(failed)))
            return False
        draft = self._session.draft
        edit = MediaEdit("parameter", self._session.revision, self._selection, before, tuple(after),
                         draft.operation_id if draft else identity(),
                         dict(path=path, mode=mode, selection_id=self._selection_id, primary=self._primary))
        return self._session.preview(edit) if preview else self._session.submit(edit)

    def request_key(self, path, *, action="add"):
        """宿主提供映射后的局部时刻。重复段未消歧时禁止写键。"""
        f = self._schema[path]
        if (not self._editable(f) or not f.animatable or not self._context
                or self._context["ambiguous"] or action not in ("add", "update", "remove")):
            return False
        edit = MediaEdit("key", self._session.revision, self._selection, None, self.values_for(path),
                         context={**self._context, "path": path, "action": action,
                                  "selection_id": self._selection_id})
        return self._session.submit(edit)

    def cancel_edit(self):
        self._menu.close()
        self._drag = None
        self._session.cancel()

    def reject_edit(self, operation_id, reason):
        if self._session.reject(operation_id, reason):
            self._rebuild()
            self._status.setText(str(reason))
            return True
        return False

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind in (QEvent.UngrabMouse, QEvent.Hide, QEvent.WindowDeactivate):
            self.cancel_edit()
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            idx = self._grid.indexAt(event.position().toPoint())
            if idx.isValid() and idx.column() == 0:
                f = self._schema[self._grid.entries()[idx.row()].property_id]
                if f.kind in ("number", "integer") and self._editable(f):
                    self._drag = f, event.position().x()
        elif self._drag and kind in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            f, x = self._drag
            delta = round(event.position().x()-x)*f.step
            if isfinite(delta):
                self.request_parameter(f.path, delta, mode="delta", preview=kind == QEvent.MouseMove)
            if kind == QEvent.MouseButtonRelease:
                self._drag = None
        return super().eventFilter(obj, event)
