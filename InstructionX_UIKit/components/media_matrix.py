# -*- coding: utf-8 -*-
"""声道路由矩阵。实际值、可撤回草稿和未确认的整批请求彼此隔离。"""

from math import ceil

from PySide6.QtCore import QEvent, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QHBoxLayout, QLabel, QScrollBar, QVBoxLayout, QWidget

from ..media._accessibility import _announce
from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._surface import Surface, ink
from ..media.edits import EditSession, MediaEdit
from ..media.routing import RouteMap
from ..media.sequence import EditConflict
from ..theme import T, set_font
from ._wrapped_label import WrappedLabel
from .button import Button
from .combo_box import ComboBox
from .line_edit import LineEdit
from .slider import Slider


class _Crosspoints(Surface):
    left, top, dx, dy = 112, 26, 72, 34

    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.x0 = self.y0 = 0
        self.down = self.box = self._click = None
        self._double = False
        self.setMinimumSize(220, 154)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self.owner, "_y"):
            self.owner._scrollbars()

    def _draw(self, p):
        v, r = self.owner, self.owner._map
        p.box(QRectF(self.rect()), "bg.base")
        if not r.inputs or not r.outputs:
            p.text(QRectF(self.rect()), tr(v, "media.routeOffline"), "text.secondary", "center")
            return
        w, h = self.width(), self.height()
        left, top, dx, dy = self.left, self.top, self.dx, self.dy
        row = range(self.y0//dy, min(len(r.inputs), ceil((h-top+self.y0)/dy)))
        col = range(self.x0//dx, min(len(r.outputs), ceil((w-left+self.x0)/dx)))
        p.text(QRectF(2, 0, left-4, top), tr(v, "media.routeCorner"), "text.secondary", "center")
        with p.clip(QRectF(0, top, left, h-top)):
            for i in row:
                channel = r.ports.inputs[i]
                active = v._pair and v._pair[0] == channel.id
                p.text(QRectF(4, top+i*dy-self.y0, left-10, dy), channel.name,
                       "primary" if active else "text.primary", "center", bold=bool(active))
        with p.clip(QRectF(left, 0, w-left, top)):
            for j in col:
                c = r.ports.outputs[j]
                active = v._pair and v._pair[1] == c.id
                p.text(QRectF(left+j*dx-self.x0, 0, dx, top), c.name, "primary" if active else "text.primary",
                       "center", bold=bool(active))
        with p.clip(QRectF(left, top, w-left, h-top)):
            for i in row:
                for j in col:
                    key = r.ports.inputs[i].id, r.ports.outputs[j].id
                    rect = QRectF(left+j*dx-self.x0+2, top+i*dy-self.y0+2, dx-4, dy-4)
                    db = r.value(key)
                    active, draft = v._pair == key, key in r.diff
                    disabled = bool(r.reason(key))
                    fill = "primary.subtle" if draft else "primary" if db is not None else "bg.subtle"
                    color = ("text.secondary" if disabled else "primary" if draft else
                             "on.primary" if db is not None else "text.secondary")
                    border = ("danger" if key in r.errors else "primary" if active or key in v._selected or draft
                              else "border.strong" if v._pair and v._pair[1] == key[1] else None)
                    p.box(rect, fill, T("radius.sm"), border=border, width=2 if active else 1)
                    if disabled:
                        p.line(rect.left()+5, rect.bottom()-4, rect.right()-5, rect.top()+4, ink("text.secondary", .54))
                    if active and self.hasFocus():
                        p.box(rect.adjusted(3, 3, -3, -3), None, T("radius.sm"), border=color)
                    p.text(rect, "·" if db is None else f"{db:.1f}", color, "center", bold=active)
            if self.box:
                p.box(self.box, ink("primary", .12), border="primary")

    def cell(self, pos):
        r = self.owner._map
        if pos.x() < self.left or pos.y() < self.top:
            return None
        i = int((pos.y()-self.top+self.y0)//self.dy)
        j = int((pos.x()-self.left+self.x0)//self.dx)
        if i < len(r.inputs) and j < len(r.outputs):
            return r.ports.inputs[i].id, r.ports.outputs[j].id
        return None

    def wheelEvent(self, event):
        delta = event.pixelDelta()
        if delta.isNull():
            delta = event.angleDelta()
        bar = self.owner._x if abs(delta.x()) > abs(delta.y()) else self.owner._y
        bar.setValue(bar.value()-(delta.x() if bar is self.owner._x else delta.y()))
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and (pair := self.cell(event.position())):
            self.down = event.position(), pair
            self._double = False

    def mouseMoveEvent(self, event):
        if self.down and (event.position()-self.down[0]).manhattanLength() >= 4:
            self.box = QRectF(self.down[0], event.position()).normalized()
            self.redraw()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.down:
            return
        start, pair = self.down
        self.down = self.box = None
        if self._double:
            self._double = False
            return
        v = self.owner
        if (event.position()-start).manhattanLength() >= 4:
            if end := self.cell(event.position()):
                v.select_box(pair, end)
            self._click = None
        else:
            # 焦点回调可同步切换布局或工程，不能把同一次松手应用到新快照。
            generation = v._input_generation
            self._click = None
            if v.focus_cell(*pair) and v._pair == pair and generation == v._input_generation:
                old = v._map.value(pair)
                if v.toggle_cell(*pair):
                    self._click = pair, old, v._session.revision, v._map.ports.version
        self.redraw()

    def mouseDoubleClickEvent(self, event):
        pair, v = self.cell(event.position()), self.owner
        if pair:
            self._double, self.down, self.box = True, None, None
            if self._click and self._click[0] == pair and self._click[2:] == (v._session.revision, v._map.ports.version):
                v.edit_routes((pair,), self._click[1])
            self._click = None
            v.focus_cell(*pair)
            v._gain.setFocus()
            v._gain.selectAll()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.redraw()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.redraw()

    def event(self, event):
        if event.type() in (QEvent.UngrabMouse, QEvent.WindowDeactivate, QEvent.Hide):
            self.down = self.box = None
        return super().event(event)


class ChannelMatrix(QWidget):
    """稀疏音频发送关系。只有收到 set_routes 的新版本才会替换实际连接。"""

    cell_focused = Signal(int, int)
    route_previewed = Signal(object, object)
    routes_requested = Signal(object)
    edit_rejected = Signal(object, str)
    device_requested = Signal()

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._map = RouteMap()
        self._session = EditSession(self)
        self._session.requested.connect(self.routes_requested)
        self._session.rejected.connect(self.edit_rejected)
        self._selected, self._pair, self._invalid = set(), None, False
        self._initialized = False
        self._input_generation = 0
        self._preview = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._emit_preview)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(T("layout.gutter"))
        title = ToolRow(self)
        self._title = QLabel(self)
        bind_text(self._title, "media.routes")
        set_font(self._title, "title.sm", "semibold")
        title.addWidget(self._title)
        title.addStretch()
        self._device, self._undo = Button(parent=self), Button(parent=self)
        self._apply = Button(parent=self, variant="primary")
        for w, key in ((self._device, "routeDevices"), (self._undo, "routeReset"), (self._apply, "routeApply")):
            bind_text(w, "media."+key)
            title.addWidget(w)
        self._device.clicked.connect(self.device_requested)
        self._undo.clicked.connect(self.revert)
        self._apply.clicked.connect(self.apply_routes)
        root.addWidget(title)
        self._body = QHBoxLayout()
        self._body.setSpacing(T("layout.gutter"))
        root.addLayout(self._body, 1)
        grid = QGridLayout()
        grid.setSpacing(0)
        self._body.addLayout(grid, 1)
        self._view = _Crosspoints(self, backend)
        bind_text(self._view, "media.routes", "accessibleName")
        grid.addWidget(self._view, 0, 0)
        self._x, self._y = QScrollBar(Qt.Horizontal, self), QScrollBar(Qt.Vertical, self)
        for bar in (self._x, self._y):
            bar.valueChanged.connect(self._scroll)
        grid.addWidget(self._y, 0, 1)
        grid.addWidget(self._x, 1, 0)
        self._panel = QWidget(self)
        self._body.addWidget(self._panel)
        tools = QVBoxLayout(self._panel)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(T("layout.inline.gap"))
        self._cell = QLabel(self._panel)
        set_font(self._cell, "sm", "semibold")
        bind_text(self._cell, "media.routeCell")
        tools.addWidget(self._cell)
        fields = QGridLayout()
        self._from = ComboBox(parent=self._panel)
        self._to = ComboBox(parent=self._panel)
        self._gain = LineEdit(parent=self._panel)
        self._gain.editingFinished.connect(self._finish_gain)
        self._gain.textEdited.connect(self._validate)
        self._from.activated.connect(self._pick)
        self._to.activated.connect(self._pick)
        for i, (field, key) in enumerate(((self._from, "routeInput"), (self._to, "routeOutput"),
                                          (self._gain, "routeGain"))):
            label = QLabel(self._panel)
            bind_text(label, "media."+key)
            bind_text(field, "media."+key, "accessibleName")
            label.setBuddy(field)
            fields.addWidget(label, i, 0)
            fields.addWidget(field, i, 1)
        tools.addLayout(fields)
        self._slider = Slider(parent=self._panel)
        bind_text(self._slider, "media.routeGain", "accessibleName")
        self._slider.set_tip_enabled(False)
        self._slider.valueChanged.connect(self._slide)
        tools.addWidget(self._slider)
        row = ToolRow(self._panel)
        self._connect, self._disconnect, self._set = (Button(parent=self._panel) for _ in range(3))
        for w, key in ((self._connect, "routeConnect"), (self._disconnect, "routeDisconnect"), (self._set, "routeSet")):
            bind_text(w, "media."+key)
            row.addWidget(w)
        self._connect.clicked.connect(self._connect_selected)
        self._disconnect.clicked.connect(self._disconnect_selected)
        self._set.clicked.connect(self._typed)
        tools.addWidget(row)
        self._conflicts = ComboBox(parent=self._panel)
        bind_text(self._conflicts, "media.routeResolve", "accessibleName")
        tools.addWidget(self._conflicts)
        self._reassign = Button(parent=self._panel)
        bind_text(self._reassign, "media.routeReassign")
        self._reassign.clicked.connect(self._resolve)
        tools.addWidget(self._reassign)
        self._draft = WrappedLabel(self._panel, reserve_height=True)
        tools.addWidget(self._draft)
        tools.addStretch()
        self._status = WrappedLabel(self, reserve_height=True)
        self._warn = WrappedLabel(self, reserve_height=True)
        root.addWidget(self._status)
        root.addWidget(self._warn)
        self._arrange()
        watch(self)
        self._retranslate()

    def _arrange(self):
        narrow = self.width() < 616
        self._title.setVisible(self.width() > 400)
        self._body.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        self._panel.setMaximumWidth(16777215 if narrow else 224)
        self._panel.setMinimumWidth(0 if narrow else 196)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _retranslate(self):
        self._refresh()

    def viewport(self):
        return self._view

    def _scrollbars(self):
        v = self._view
        for bar, virtual, visible in ((self._x, v.dx*len(self._map.outputs), v.width()-v.left),
                                      (self._y, v.dy*len(self._map.inputs), v.height()-v.top)):
            bar.setRange(0, max(0, virtual-visible))
            bar.setPageStep(max(1, visible))
            bar.setVisible(virtual > visible)

    def _scroll(self):
        self._view.x0, self._view.y0 = self._x.value(), self._y.value()
        self._view.redraw()

    def _expose(self):
        v = self._view
        for bar, index, step in ((self._x, self._to.currentIndex(), v.dx), (self._y, self._from.currentIndex(), v.dy)):
            if index*step < bar.value():
                bar.setValue(index*step)
            elif (index+1)*step > bar.value()+bar.pageStep():
                bar.setValue((index+1)*step-bar.pageStep())

    def set_ports(self, ports):
        old = self._map.ports
        if ports == old:
            return True
        if ports.version < old.version or (ports.version == old.version and (old.inputs or old.outputs)):
            return False
        self._map.set_ports(ports)
        self._stop_input()
        if self._session.pending:
            self._session.reject(self._session.pending.operation_id, tr(self, "media.routeMissing"))
        for box, channels in ((self._from, ports.inputs), (self._to, ports.outputs)):
            box.clear()
            for c in channels:
                box.addItem(c.name, c.id)
        self._scrollbars()
        self._selected = {k for k in self._selected if k[0] in self._map.inputs and k[1] in self._map.outputs}
        if self._pair not in self._selected:
            self._pair = next(iter(self._selected), None)
        if self._pair is None and ports.inputs and ports.outputs:
            self._pair = ports.inputs[0].id, ports.outputs[0].id
            self._selected = {self._pair}
        self._invalid = False
        self._refresh()
        self._expose()
        return True

    def set_routes(self, routes, revision, *, operation_id=None, reset=False):
        candidate = RouteMap()
        candidate.replace(routes)
        if not reset and self._initialized and revision == self._session.revision:
            # 相同快照是幂等刷新，保留尚未提交的输入、拒绝原因和待回执请求。
            return type(revision) is int and operation_id is None and candidate.actual == self._map.actual
        if not self._session.sync(revision, operation_id=operation_id, reset=reset):
            return False
        self._initialized = True
        self._map.replace(candidate.actual, clear=reset or operation_id is not None)
        self._invalid = False
        self._stop_input()
        self._refresh()
        return True

    def routes(self):
        return dict(self._map.actual)

    def changes(self):
        return self._map.changes()

    def conflicts(self):
        return self._map.conflicts()

    def output_summary(self, output_id):
        return self._map.summary(output_id)

    def _pick(self, index):
        if not self.focus_cell(self._from.currentData(), self._to.currentData()):
            self._refresh()

    def focus_cell(self, input_id, output_id):
        if self._invalid or input_id not in self._map.inputs or output_id not in self._map.outputs:
            return False
        self._pair = input_id, output_id
        self._selected = {self._pair}
        self._refresh()
        self._expose()
        self.cell_focused.emit(input_id, output_id)
        if self._pair == (input_id, output_id):
            _announce(self._view, self.describe(input_id, output_id))
        return True

    def select_box(self, start, end):
        if self._invalid:
            return False
        indices = []
        for axis, channels in enumerate((self._map.inputs, self._map.outputs)):
            lookup = {k: i for i, k in enumerate(channels)}
            a, b = sorted((lookup[start[axis]], lookup[end[axis]]))
            indices.append(tuple(channels)[a:b+1])
        self._selected = {(i, j) for i in indices[0] for j in indices[1]}
        self._pair = end
        self._refresh()
        self.cell_focused.emit(*end)
        return True

    def _reason(self, code):
        key = {"missing": "routeMissing", "offline": "routeOffline", "disabled": "routeDisabled", "gain": "range"}
        return tr(self, "media."+key[code]) if code in key else code

    def _name(self, key):
        a, b = key
        i, o = self._map.inputs.get(a), self._map.outputs.get(b)
        return f"{i.name if i else a} → {o.name if o else b}"

    def describe(self, input_id, output_id):
        pair = input_id, output_id
        r = self._map
        value = r.value(pair)
        text = ("{:.1f} dB".format(value) if value is not None else tr(self, "media.routeOpen"))
        reason = self._reason(r.reason(pair) or r.errors.get(pair, ""))
        if reason:
            text += "   ·   "+reason
        i, o = r.inputs.get(input_id), r.outputs.get(output_id)
        return tr(self, "media.routePair", input=i.name if i else str(input_id), output=o.name if o else str(output_id),
                  value=text)

    def _connect_selected(self):
        self.edit_routes(sorted(self._selected), 0.)

    def _disconnect_selected(self):
        self.edit_routes(sorted(self._selected), None)

    def _check_db(self):
        try:
            value = float(self._gain.text().strip().removesuffix("dB"))
        except ValueError:
            return None
        gain = self._map.ports.gain
        return value if gain and gain.valid(value) else None

    def _validate(self):
        self._invalid = self._check_db() is None
        self._gain.set_error(self._invalid)
        self._update_status()

    def _finish_gain(self):
        if self._gain.isModified():
            self._typed()

    def _typed(self):
        if self._gain.isEnabled():
            self._validate()
            if not self._invalid:
                self.edit_routes(sorted(self._selected), self._check_db())

    def _slide(self, tick):
        gain = self._map.ports.gain
        if gain and self._pair:
            db = round(gain.minimum+tick*gain.step, 12)
            if self.edit_routes(sorted(self._selected), db):
                self._preview = tuple(sorted(self._selected)), db
                if not self._timer.isActive():
                    self._timer.start(16)

    def _emit_preview(self):
        # 回调期间的下一笔拖动需要保留，过时的增益不可覆盖已改写的草稿。
        preview, self._preview = self._preview, None
        if preview:
            pairs, gain = preview
            if all(self._map.value(pair) == gain for pair in pairs):
                self.route_previewed.emit(pairs, gain)

    def toggle_cell(self, input_id, output_id):
        pair = input_id, output_id
        return self.edit_routes((pair,), 0. if self._map.value(pair) is None else None)

    def edit_routes(self, pairs, db):
        if self._invalid or self._session.pending or not self._initialized:
            return False
        try:
            self._map.update(tuple(pairs), db)
        except EditConflict as exc:
            self.focus_cell(*exc.target)
            self._note(tr(self, "media.routeConflict", name=self._name(exc.target), reason=self._reason(exc.code)))
            return False
        self._refresh()
        return True

    def revert(self):
        if not self._session.pending:
            self._stop_input()
            self._invalid = False
            self._map.replace(self._map.actual, clear=True)
            self._refresh()

    def _resolve(self):
        if self._conflicts.currentIndex() >= 0 and self._pair:
            self.reassign(self._conflicts.currentData(), self._pair)

    def reassign(self, conflict, pair):
        if self._session.pending or self._invalid:
            return False
        try:
            self._map.reassign(tuple(conflict), pair)
        except EditConflict as exc:
            self._note(self._reason(exc.code))
            return False
        self._refresh()
        return True

    def apply_routes(self):
        if not self.changes() or self.conflicts() or self._invalid or self._session.pending:
            return False
        changes = self.changes()
        before = tuple(c.before for c in changes)
        edit = MediaEdit("routes", self._session.revision, tuple(c.pair for c in changes), before, changes,
                         context={"layout": self._map.ports.version})
        self._stop_input()
        sent = self._session.submit(edit)
        self._refresh()
        return sent

    def reject_routes(self, operation_id, reason, *, errors=None):
        if self._session.reject(operation_id, reason):
            self._map.errors = dict(errors or {})
            self._refresh()
            self._note(str(reason))
            return True
        return False

    def _note(self, message):
        self._warn.setText(message)
        self._warn.setVisible(bool(message))
        self._warn.setToolTip(message)

    def _update_status(self):
        r, pending = self._map, bool(self._session.pending)
        issues, changes = r.conflicts(), r.changes()
        self._undo.setEnabled(not pending and (bool(changes) or self._invalid))
        self._apply.setEnabled(not pending and not self._invalid and bool(changes) and not issues)
        self._slider.setEnabled(self._gain.isEnabled() and not self._invalid)
        self._status.setText(tr(self, "media.routeCount", i=len(r.inputs), o=len(r.outputs), n=len(r.actual)))
        drafts = [tr(self, "media.pending" if pending else "media.routeDraft", n=len(changes))]
        outputs = set(c.pair[1] for c in changes)
        if outputs:
            names = ", ".join(c.name for c in r.ports.outputs if c.id in outputs)
            drafts.append(tr(self, "media.routeAffected", names=names))
        if len(self._selected) > 1:
            drafts.append(tr(self, "media.routeSelect", n=len(self._selected)))
        self._draft.setText("   ·   ".join(drafts))
        self._conflicts.clear()
        for k, reason in issues.items():
            self._conflicts.addItem(self._name(k)+"   "+self._reason(reason), k)
        self._conflicts.setVisible(bool(issues))
        self._reassign.setVisible(bool(issues))
        self._reassign.setEnabled(self._gain.isEnabled() and not self._invalid)
        notices = []
        if self._invalid:
            g = r.ports.gain
            notices.append(tr(self, "media.routeInvalid", a=g.minimum, b=g.maximum, s=g.step))
        elif self._pair and (why := r.reason(self._pair)):
            notices.append(self._reason(why))
        if self._pair:
            outputs.add(self._pair[1])
        for dst in sorted(outputs):
            info = r.summary(dst)
            if len(info.sources) > 1 and dst in r.outputs:
                names = ", ".join(r.inputs[k].name if k in r.inputs else str(k) for k, _ in info.sources)
                notices.append(tr(self, "media.routeSum", dst=r.outputs[dst].name, sources=names,
                                  db=f"{info.upper_db:+.2f}"))
        self._note("   ·   ".join(notices))

    def _refresh(self):
        r, pair, g = self._map, self._pair, self._map.ports.gain
        editable = bool(self._initialized and pair and not self._session.pending and not r.reason(pair))
        self._device.setVisible(bool(r.ports.offline_inputs or r.ports.offline_outputs or not r.inputs or not r.outputs))
        for control in (self._connect, self._disconnect, self._gain, self._set):
            control.setEnabled(editable)
        if pair:
            self._from.setCurrentIndex(self._from.findData(pair[0]))
            self._to.setCurrentIndex(self._to.findData(pair[1]))
        self._view.setAccessibleDescription(self.describe(*pair) if pair else "")
        db = r.value(pair) if pair else None
        if not self._invalid:
            self._gain.set_error(False)
            self._gain.setText("" if db is None else f"{db:g} dB")
            self._gain.setModified(False)
            self._gain.setPlaceholderText(tr(self, "media.routeOpen"))
        if g:
            with QSignalBlocker(self._slider):
                self._slider.setRange(0, int((g.maximum-g.minimum)/g.step+1e-8))
                self._slider.setValue(round(((db or 0)-g.minimum)/g.step))
        self._update_status()
        self._view.redraw()

    def _stop_input(self):
        self._input_generation += 1
        self._timer.stop()
        self._preview = None
        view = self._view
        view.down = view._click = view.box = None
        view._double = False
        if self._slider.isSliderDown():
            with QSignalBlocker(self._slider):
                self._slider._finish_touch(cancel=True)
                self._slider.setSliderDown(False)

    def on_ui_deactivated(self):
        self._stop_input()

    def hideEvent(self, event):
        self.on_ui_deactivated()
        super().hideEvent(event)
