# -*- coding: utf-8 -*-
"""审片标记与区间批注。长列表只按视图请求的行读取，筛选不写入工程。"""

from dataclasses import replace

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, Qt
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QTableView, QVBoxLayout, QWidget

from ..i18n import bind_text, tr
from ..media.edits import identity
from ..media._targets import hit_size, edge_radius
from ..media.sequence import EditConflict
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .line_edit import LineEdit


class _MarkModel(QAbstractTableModel):
    headings = ("markTitle", "startAt", "markRange", "markOwner", "markKind", "markStatus")

    def __init__(self, review):
        super().__init__(review)
        self.review, self.rows = review, []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headings)

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal and 0 <= section < len(self.headings):
            return tr(self.review, "media."+self.headings[section])
        return None

    def data(self, index, role):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        review = self.review
        frame, visible, mark = self.rows[index.row()]
        if role == Qt.ToolTipRole:
            return mark.note or mark.id
        if role == Qt.UserRole:
            return mark.id
        if role != Qt.DisplayRole:
            return None
        state = "markHidden" if not visible else "done" if mark.done else "openMark"
        return (mark.title or mark.id, str(frame) if frame is not None else "—",
                str(mark.duration or "—"), mark.owner or tr(review, "media.project"),
                mark.kind or tr(review, "media.mark"), tr(review, "media."+state))[index.column()]


class Review(QWidget):
    """单个选区、聚合和筛选可以独立变化；仅保存或拖放提交媒体编辑。"""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.current = self.cluster = self.gesture = self.preview = None
        self.hits = []
        self.filters = {}
        self.allowed = set()
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(T("layout.inline.gap"))
        self.query = LineEdit(parent=self)
        bind_text(self.query, "media.searchMarks", "placeholderText")
        self.done_only = CheckBox(parent=self)
        bind_text(self.done_only, "media.hideDone")
        self.reset = Button(parent=self)
        bind_text(self.reset, "media.clearFilter")
        self.count = QLabel(self)
        set_font(self.count, "sm")
        self._line(self.query, self.done_only, self.reset, self.count)
        self.model = _MarkModel(self)
        self.table = QTableView(self)
        self.table.setModel(self.model)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(T("layout.control.h.md"))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(T("layout.control.h.md")*4)
        bind_text(self.table, "media.review", "accessibleName")
        self.column.addWidget(self.table)
        self.table.selectionModel().currentRowChanged.connect(self._picked)
        self.title, self.start, self.duration, self.kind, self.note = [
            LineEdit(parent=self) for _ in range(5)]
        for widget, label in zip((self.title, self.start, self.duration, self.kind, self.note),
                                 ("markTitle", "startAt", "markRange", "markKind", "note")):
            bind_text(widget, "media."+label, "accessibleName")
            bind_text(widget, "media."+label, "placeholderText")
        bind_text(self.duration, "media.markRangeTip", "toolTip")
        self.done = CheckBox(parent=self)
        bind_text(self.done, "media.done")
        self.link = ComboBox(parent=self)
        bind_text(self.link, "media.markOwner", "accessibleName")
        self._line(self.title, self.start, self.duration, self.kind, self.done)
        self.save, self.remove, self.jump = [Button(parent=self) for _ in range(3)]
        for w, k in ((self.save, "commitMark"), (self.remove, "remove"), (self.jump, "jump")):
            bind_text(w, "media."+k)
        self._line(self.note, self.link, self.save, self.jump, self.remove)
        self.save.clicked.connect(self._save)
        self.remove.clicked.connect(self._remove)
        self.jump.clicked.connect(self._jump)
        self.query.textChanged.connect(self._filter)
        self.done_only.toggled.connect(self._filter)
        self.reset.clicked.connect(self.clear_filter)
        self.retranslate()

    def _line(self, *children):
        line = QHBoxLayout()
        line.setSpacing(T("layout.inline.gap"))
        for child in children:
            line.addWidget(child)
        self.column.addLayout(line)

    def retranslate(self):
        old = self.link.currentIndex()
        self.link.set_items([tr(self, "media.markOwner"), tr(self, "media.project"), tr(self, "media.assignClip")])
        self.link.setCurrentIndex(max(old, 0))
        self.reload()

    def _filter(self):
        self.cluster = None
        self.reload()

    def clear_filter(self):
        self.filters = {}
        self.query.clear()
        self.done_only.setChecked(False)
        self._filter()

    def _accept(self, m):
        text = (m.title+" "+m.note+" "+m.kind+" "+m.id).casefold()
        if self.done_only.isChecked() and m.done:
            return False
        if self.query.text().casefold() not in text or self.filters.get("text", "").casefold() not in text:
            return False
        return all(getattr(m, k) == v for k, v in self.filters.items() if k != "text")

    def reload(self):
        seq = self.owner.sequence()
        if seq is None:
            return
        rows = []
        self.allowed = set()
        for m in seq.markers:
            if self._accept(m):
                self.allowed.add(m.id)
                if self.cluster is None or m.id in self.cluster:
                    rows.append((*seq.marker_at(m), m))
        rows.sort(key=lambda v: (v[0] is None, v[0], v[2].owner or "", v[2].id))
        old_row = self.table.currentIndex().row()
        deleted = self.current and self.current not in seq.marker_map
        self.model.beginResetModel()
        self.model.rows = rows
        self.model.endResetModel()
        self.count.setText(tr(self, "media.markCount", shown=len(rows), total=len(seq.markers)))
        row = next((i for i, entry in enumerate(rows) if entry[2].id == self.current), -1)
        if row < 0 and deleted and rows:
            row = min(max(0, old_row), len(rows)-1)
        self.current = None
        if row >= 0:
            self.table.selectRow(row)
        self._refresh()
        self.owner.viewport().redraw()

    def _picked(self, current, previous):
        if not current.isValid() or current.row() >= len(self.model.rows):
            return
        self.current = self.model.rows[current.row()][2].id
        self._refresh()
        self.owner.marker_activated.emit(self.current, "review")
        self.owner.viewport().redraw()

    def _refresh(self):
        seq = self.owner.sequence()
        mark = seq.marker_map.get(self.current)
        can_edit = bool(mark and not self.owner._tools.readonly and not mark.locked)
        for child in (self.title, self.start, self.duration, self.kind, self.done, self.save,
                      self.remove, self.note, self.link):
            child.setEnabled(can_edit)
        self.jump.setEnabled(bool(mark and seq.marker_at(mark)[1]))
        self.title.setText(mark.title if mark else "")
        frame = seq.marker_at(mark)[0] if mark else None
        self.start.setText(str(frame) if frame is not None else "")
        self.duration.setText(str(mark.duration) if mark and mark.duration else "")
        self.note.setText(mark.note if mark else "")
        self.kind.setText(mark.kind if mark else "")
        self.done.setChecked(bool(mark and mark.done))
        self.link.setCurrentIndex(0)

    def _jump(self):
        self.owner.jump_to_marker(self.current)

    def _remove(self):
        self.owner.request_edit("marker_remove", self.current)

    def _save(self):
        seq = self.owner.sequence()
        mark = seq.marker_map.get(self.current)
        if not mark:
            return
        try:
            i = self.link.currentIndex()
            owner = (mark.owner, None, self.owner.selected_clip())[i]
            if i == 2 and not owner:
                raise EditConflict("anchor", mark.id)
            duration = int(self.duration.text()) if self.duration.text() else None
            frame = int(self.start.text()) if self.start.text() else None
            if (frame, owner) != (seq.marker_at(mark)[0], mark.owner):
                if frame is None:
                    raise EditConflict("marker", mark.id)
                mark = seq.marker_for(mark.id, frame, owner=owner)
            edited = replace(mark, title=self.title.text(), note=self.note.text(), kind=self.kind.text(),
                             duration=duration, done=self.done.isChecked())
            self.owner.request_edit("marker", mark.id, value=edited)
        except ValueError as error:
            self.owner._tools.conflict(error if isinstance(error, EditConflict) else EditConflict("invalid"))

    def draw(self, p, lanes, a, b, top):
        self.hits = []
        seq, idx = lanes.tools.sequence, lanes.tools.index
        size = hit_size(lanes.view)
        mid = top + size/2
        self.area = QRectF(lanes.view.left(), top, lanes.view.span(), size*2)
        p.box(self.area, "bg.subtle", T("radius.sm"))
        groups = []
        for m in idx.markers(a, b):
            if m.id not in self.allowed:
                continue
            t = seq.marker_at(m)[0]
            x = lanes.x(t)
            if m.duration:
                r = QRectF(x, top+size+2, max(1, lanes.x(t+m.duration)-x), size-4)
                visible = r.intersected(self.area)
                p.box(visible, "primary.subtle", 2, border="primary" if m.id == self.current else "border")
                p.text(visible.adjusted(4, 0, -4, 0), m.title or m.id)
                self.hits.append((r, (m.id,), True))
            elif groups and x-groups[-1][0] < 24:
                groups[-1][1].append(m.id)
            else:
                groups.append((x, [m.id]))
        for x, keys in groups:
            col = "primary" if self.current in keys else "success" if seq.marker_map[keys[0]].done else "warning"
            r = QRectF(x-size/2, top, size, size)
            self.hits.append((r, tuple(keys), False))
            if len(keys) > 1:
                r = QRectF(x-15, mid-10, 30, 20)
                p.box(r, col, 8)
                p.text(r, str(len(keys)), "on.primary", "center", "xs", True)
            else:
                p.polygon(((x-7, mid-7), (x+7, mid-7), (x, mid+5)), col)
        if self.preview:
            start, duration = self.preview
            x = lanes.x(start)
            p.box(QRectF(x, top, max(2, lanes.x(start+duration)-x), size*2-2), None, 2, border="primary", width=2)
        return top+size*2+2

    def press(self, event, lanes):
        pos = event.position()
        if not hasattr(self, "area") or not self.area.contains(pos):
            return False
        frame = lanes.view.frame_at(pos.x())
        hits = [h for h in reversed(self.hits) if h[0].contains(pos)]
        if hits:
            box, ids, span = min(hits, key=lambda h: (abs(h[0].center().x()-pos.x()), h[1]))
            if len(ids) > 1:
                self.cluster = set(ids)
                self.current = None
                self.reload()
                return True
            self.cluster = None
            self.current = ids[0]
            self.reload()
            kind = "move"
            if span and min(abs(box.left()-pos.x()), abs(box.right()-pos.x())) < min(
                    edge_radius(lanes.view, 6), box.width()/3):
                kind = "left" if pos.x() < box.center().x() else "right"
            self.gesture = kind, self.current, frame
            return True
        self.gesture = "new", None, frame
        return True

    def move(self, event, lanes):
        if not self.gesture or lanes.tools.readonly:
            return
        kind, key, start = self.gesture
        frame = lanes.view.frame_at(event.position().x(), endpoint=True)
        if kind == "new":
            self.preview = min(frame, start), abs(frame-start)
        else:
            seq = self.owner.sequence()
            mark = seq.marker_map[key]
            a = seq.marker_at(mark)[0]
            b = a+(mark.duration or 0)
            if kind == "move":
                self.preview = a+frame-start, b-a
            else:
                self.preview = (frame, b-frame) if kind == "left" else (a, frame-a)
        lanes.view.redraw()

    def release(self, event, lanes):
        if self.gesture and self.preview and not lanes.tools.readonly:
            kind, key, _ = self.gesture
            a, length = self.preview
            seq = self.owner.sequence()
            mark = seq.marker_map.get(key)
            try:
                if length < 0 or (length == 0 and (not mark or mark.duration)):
                    raise EditConflict("duration", key)
                if a < seq.start or a+max(1, length) > seq.visible_end:
                    raise EditConflict("bounds", key)
                if mark:
                    edited = seq.marker_for(key, a, owner=mark.owner, duration=length or None,
                                            title=mark.title, note=mark.note, kind=mark.kind, done=mark.done)
                    self.owner.request_edit("marker", key, value=edited)
                else:
                    self.owner.add_marker(frame=a, duration=length)
            except EditConflict as error:
                self.owner._tools.conflict(error)
        self.cancel()
        lanes.view.redraw()

    def cancel(self):
        self.gesture = self.preview = None
