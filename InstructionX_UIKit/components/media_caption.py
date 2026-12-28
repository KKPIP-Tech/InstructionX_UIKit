# -*- coding: utf-8 -*-
"""字幕编辑器。播放、主动定位、文本草稿和宿主项目修订各自独立。"""

from dataclasses import replace
from math import isfinite

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QHBoxLayout, QHeaderView, QLabel, QSizePolicy,
    QTableView, QVBoxLayout, QWidget,
)

from ..i18n import bind_text, set_language, tr, watch
from ..media._rows import ToolRow
from ..media.captions import CaptionCue, CaptionPolicy, CaptionTrack, grapheme_boundaries
from ..media.edits import EditSession, identity
from ..media.sequence import EditConflict
from ..media.timing import MediaWindow
from ..theme import T, set_font
from ._media_caption_batch import BatchReview
from ._media_cues import CaptionPicture, CueLane, CueModel, CueText
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .line_edit import LineEdit
from .segmented import SegmentedControl


def _line(layout, *items):
    row = QHBoxLayout()
    row.setSpacing(T("layout.inline.gap"))
    for i in items:
        if i is None:
            row.addStretch()
        else:
            row.addWidget(i)
    layout.addLayout(row)
    return row


class CaptionEditor(QWidget):
    """同一选择和时间窗可切换轨道、列表。时间使用项目整帧，排除结束帧。"""

    cue_previewed = Signal(object)
    cue_edit_requested = Signal(object)
    conflict_found = Signal(object)
    seek_requested = Signal(str, int, str)
    selected_changed = Signal(str)
    window_changed = Signal(object)
    composing_changed = Signal(bool)
    edit_rejected = Signal(object, str)
    cancelled = Signal(object)
    anchor_requested = Signal(object)
    transcription_requested = Signal(object)
    transcription_cancelled = Signal(object)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._session = EditSession(self)
        self._session.previewed.connect(self.cue_previewed)
        self._session.requested.connect(self._publish)
        self._session.cancelled.connect(self.cancelled)
        self._session.rejected.connect(self.edit_rejected)
        self._track = CaptionTrack((), 1)
        self._window = MediaWindow(0, 1)
        self._position, self._active, self._problems = 0, (), ()
        self._language = self._second = self._selected = self._sequence = None
        self._dirty = self._changed = self._loading = False
        self._follow, self._review = False, False
        self._await_anchor = None
        self._buttons = {}
        self._batch = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(T("layout.inline.gap"))
        title = QLabel(self)
        set_font(title, "title.sm", "semibold")
        bind_text(title, "media.caption")
        self._locale = ComboBox(parent=self)
        self._pair = CheckBox(parent=self)
        self._link = CheckBox(parent=self)
        self._switch = SegmentedControl(parent=self)
        bind_text(self._locale, "media.cueLang", "accessibleName")
        bind_text(self._pair, "media.cuePair")
        bind_text(self._link, "media.cueLink")
        bind_text(self._switch, "media.editMode", "accessibleName")
        toolbar = ToolRow(self)
        self._layout.addWidget(toolbar)
        for item in (title, self._locale, self._pair, self._link):
            toolbar.addWidget(item)
        toolbar.addStretch()
        toolbar.addWidget(self._button("cueBatch", self.show_batch_review))
        toolbar.addWidget(self._switch)
        self._body_layout = QHBoxLayout()
        self._body_layout.setSpacing(T("layout.gutter"))
        self._layout.addLayout(self._body_layout, 1)
        self._init_table()
        self._picture = CaptionPicture(self, backend)
        self._body_layout.addWidget(self._picture, 5)
        self._form = QVBoxLayout()
        self._form.setSpacing(T("layout.inline.gap"))
        self._body_layout.addLayout(self._form, 6)
        self._init_form()
        self._lane = CueLane(self, backend)
        bind_text(self._lane, "media.cueTrack", "accessibleName")
        self._layout.addWidget(self._lane)
        self._status = QLabel(self)
        self._status.setTextFormat(Qt.PlainText)
        self._status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._summary = QLabel(self)
        set_font(self._summary, "sm")
        _line(self._layout, self._status, self._summary).setStretch(0, 1)
        self._locale.activated.connect(self._local_change)
        self._pair.toggled.connect(self._resize_lane)
        self._switch.currentChanged.connect(self.set_review_mode)
        watch(self)
        self._retranslate()
        self._load()
        self._resize_lane()

    def _button(self, key, slot, primary=False):
        b = Button(parent=self, variant="primary") if primary else Button(parent=self)
        bind_text(b, "media."+key)
        b.clicked.connect(slot)
        self._buttons[key] = b
        return b

    def _init_table(self):
        self._list = QWidget(self)
        self._body_layout.addWidget(self._list, 6)
        column = QVBoxLayout(self._list)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(T("layout.inline.gap"))
        self._query = LineEdit(parent=self._list)
        bind_text(self._query, "media.cueFind", "placeholderText")
        bind_text(self._query, "media.cueFind", "accessibleName")
        _line(column, self._query, self._button("cueNext", self.next_issue))
        table = self._table = QTableView(self._list)
        self._model = CueModel(self)
        table.setModel(self._model)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(40)
        header = table.horizontalHeader()
        header.setDefaultSectionSize(102)
        header.setMinimumSectionSize(58)
        header.setFixedHeight(32)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.resizeSection(3, 82)
        table.setMinimumHeight(148)
        bind_text(table, "media.cueList", "accessibleName")
        column.addWidget(table, 1)
        table.selectionModel().currentRowChanged.connect(self._picked)
        self._query.textChanged.connect(self._filter)
        self._list.hide()

    def _init_form(self):
        self._info = QLabel(self)
        set_font(self._info, "sm")
        self._form.addWidget(self._info)
        self._body = CueText(self)
        bind_text(self._body, "media.cueEditor", "accessibleName")
        bind_text(self._body, "media.cueEditor", "placeholderText")
        self._form.addWidget(self._body, 1)
        self._start, self._end = LineEdit(parent=self), LineEdit(parent=self)
        for w, key in ((self._start, "startAt"), (self._end, "cueEnd")):
            bind_text(w, "media."+key, "accessibleName")
            bind_text(w, "media."+key, "toolTip")
            bind_text(w, "media."+key, "placeholderText")
            w.setLayoutDirection(Qt.LeftToRight)
            w.textEdited.connect(self._edited)
        arrow = QLabel("→", self)
        _line(self._form, self._start, arrow, self._end, self._button("cueAlign", self._align))
        self._actions = ToolRow(self)
        self._form.addWidget(self._actions)
        for key, callback in (("cueAdd", self._new), ("split", self._split), ("cueJoin", self._join)):
            self._actions.addWidget(self._button(key, callback))
        self._confirm = _line(self._form, self._button("remove", self._remove),
                              self._button("cueReload", self.reload), None,
                              self._button("cueSave", self._save, True))
        self._inherit_choice = SegmentedControl(parent=self)
        self._form.addWidget(self._inherit_choice)
        self._inherit_choice.hide()
        self._inherit_choice.currentChanged.connect(self._take_side)
        self._body.textChanged.connect(self._edited)
        self._body.composing_changed.connect(self._ime)

    def _retranslate(self):
        self._switch.set_items([tr(self, "media.cueTrack"), tr(self, "media.cueList")], emit=False)
        self._switch.set_current(int(self._review), animate=False, emit=False)
        self._inherit_choice.set_items([tr(self, "media.cueInherit"), tr(self, "media.cueLeft"),
                                        tr(self, "media.cueRight")], emit=False)
        self._filter()
        self._info_text()
        self._render()
        self._report()

    def set_cues(self, cues, *, frame_rate=None, revision, operation_id=None, reset=False, sequence=None):
        """接收宿主快照。刷新时保留相同 ID 的未提交正文和输入法光标。"""
        track = CaptionTrack(cues, self._track.clock.rate if frame_rate is None else frame_rate, revision=revision, policy=self._track.policy)
        old = self.selected()
        submitted = self._session.pending
        if not self._session.sync(revision, operation_id=operation_id, reset=reset):
            return False
        self._lane.cancel()
        self._track, self._sequence = track, sequence
        if self._batch:
            self._batch.sync(reset=reset)
        self._await_anchor = None
        languages = tuple(dict.fromkeys(c.language for c in track.cues))
        self._locale.set_items(list(languages))
        if self._language not in languages and languages:
            self._language = languages[0]
        self._locale.setCurrentIndex(self._locale.findText(self._language or ""))
        if reset or self._selected not in track.by_id:
            self._selected = next((c.id for c in track.cues if c.language == self._language), None)
        cue = self.selected()
        if not reset and old and cue and old.id == cue.id and (self._dirty or self._body.composing) and not (
                operation_id is not None and submitted and old.id in submitted.targets):
            self._changed |= old.text != cue.text
            if old.start != cue.start and self._start.text() == str(old.start):
                self._start.setText(str(cue.start))
            if old.end != cue.end and self._end.text() == str(old.end):
                self._end.setText(str(cue.end))
            self._update_buttons()
            self._info_text()
        else:
            self._load()
        if reset and track.cues:
            self._window = MediaWindow(track.cues[0].start, max(c.end for c in track.cues))
        self._conflicts(track.problems)
        self._resize_lane()
        self._filter()
        self.set_playhead(self._position)
        self._report()
        return True

    def set_policy(self, policy):
        if not isinstance(policy, CaptionPolicy):
            raise TypeError("需要 CaptionPolicy")
        self._lane.cancel()
        self._track = CaptionTrack(self._track.cues, self._track.clock.rate, revision=self._track.revision,
                                   policy=policy)
        self._conflicts(self._track.problems)
        self._filter()
        self._report()

    def set_locale(self, language, *, ui_language=None, second=None, linked=False):
        if ui_language is not None:
            set_language(ui_language, root=self)
        if self._blocked() and self._language != language:
            return False
        if second == language:
            raise ValueError("双语显示需要两种不同的语言")
        c = self.selected()
        self._language, self._second = language, second
        self._locale.setCurrentIndex(self._locale.findText(language))
        self._pair.setChecked(bool(second))
        self._link.setChecked(bool(second and linked))
        if not c or c.language != language:
            group = self._track.pairs.get(c.pair, ()) if c and c.pair else ()
            target = next((i for i in group if i.language == language), None)
            target = target or next((i for i in self._track.cues if i.language == language), None)
            self._selected = target.id if target else None
            self._load()
        self._resize_lane()
        self._filter()
        self._report()
        return True

    def _local_change(self):
        language = self._locale.currentText()
        other = self._language if self._second == language else self._second
        if not self.set_locale(language, second=other if self._pair.isChecked() else None,
                               linked=self._link.isChecked()):
            self._locale.setCurrentIndex(self._locale.findText(self._language))

    def languages(self):
        if not self._language:
            return ()
        if self._pair.isChecked():
            other = self._second or next((self._locale.itemText(i) for i in range(self._locale.count())
                                          if self._locale.itemText(i) != self._language), None)
            if other and other != self._language:
                return self._language, other
        return (self._language,)

    def _resize_lane(self):
        self._pair.setEnabled(bool(self._second or self._locale.count() > 1))
        pair = len(self.languages()) > 1
        self._link.setVisible(pair)
        if not pair:
            self._link.setChecked(False)
        self._lane.setFixedHeight(140 if pair else 104)
        self._render()

    def set_review_mode(self, enabled):
        self._review = bool(enabled)
        self._switch.set_current(int(self._review), animate=False, emit=False)
        self._list.setVisible(self._review)
        self._body_layout.removeWidget(self._picture)
        self._form.removeWidget(self._picture)
        if self._review:
            self._form.insertWidget(0, self._picture, 2)
        else:
            self._body_layout.insertWidget(1, self._picture, 5)
        self._picture.show()
        self._resize_body()
        self._sync_row()

    def _resize_body(self):
        narrow = self.width() < (780 if self._review else 680)
        self._body_layout.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_body()

    def set_picture(self, image, *, safe=(.06, .08, .88, .84)):
        x, y, w, h = safe
        if not (0 <= x < x+w <= 1 and 0 <= y < y+h <= 1):
            raise ValueError("安全框须位于图像内")
        self._picture.image = QImage(image) if image is not None else QImage()
        self._picture.safe = safe
        self._picture.redraw()

    def set_speech(self, peaks, start, end, *, edges=(), tolerance=0, source_revision=None, connected=True):
        """起止、吸附点和容差均用项目帧，断链立即清空。"""
        values = tuple(map(float, peaks)) if connected else ()
        if end <= start or tolerance < 0 or any(not isfinite(x) or not 0 <= x <= 1 for x in values):
            raise ValueError("语音波形或区间无效")
        self._lane.wave = (start, end, values) if values else ()
        self._lane.edges = tuple(sorted(set(edges))) if connected else ()
        self._lane.tolerance, self._lane.source_revision = tolerance, source_revision
        self._lane.redraw()

    def set_window(self, start, end):
        self._window = MediaWindow(start, end)
        self._lane.redraw()

    def set_follow(self, enabled):
        self._follow = bool(enabled)

    def set_playhead(self, frame):
        if type(frame) is not int:
            raise ValueError("播放头使用项目整帧")
        previous = self._active
        self._position = frame
        self._active = tuple(c.id for c in self._track.active(frame))
        if previous != self._active:
            for key in set(self._active+previous):
                if (row := self._model.indexes.get(key)) is not None:
                    self._model.dataChanged.emit(self._model.index(row, 0), self._model.index(row, 3))
                    if self._follow and key in self._active and not self._body.composing:
                        self._table.scrollTo(self._model.index(row, 0))
        self._render()

    def _current(self):
        return tuple(self._track.by_id[key] for lang in self.languages() for key in self._active
                     if key in self._track.by_id and self._track.by_id[key].language == lang)

    def active_cues(self):
        return self._current()

    def selected(self):
        return self._track.by_id.get(self._selected)

    def track(self):
        return self._track

    def viewport(self):
        return self._lane

    def _batch_view(self):
        if self._batch is None:
            self._batch = BatchReview(self)
        return self._batch

    def show_batch_review(self):
        self._batch_view().show_review()

    def set_caption_sources(self, sources, *, kinds=("transcribe", "translate")):
        self._batch_view().configure(sources, kinds)

    def request_candidates(self, kind, source_id, start, end, language):
        return self._batch_view().begin(kind, source_id, start, end, language)

    def set_candidates(self, job, cues=(), *, error=None):
        return self._batch_view().receive(job, cues, error)

    def cancel_candidates(self):
        return self._batch_view().stop()

    def is_composing(self):
        return self._body.composing

    def select_cue(self, key, *, notify=False, origin="list"):
        if key not in self._track.by_id or self._body.composing:
            return False
        if key != self._selected:
            if self._blocked():
                self._report(tr(self, "media.cueUnsaved"))
                return False
            self._selected = key
            self._load()
        self._sync_row()
        self._report()
        self._render()
        if notify:
            self.selected_changed.emit(key)
            self.seek_requested.emit(key, self.selected().start, origin)
        return True

    def _sync_row(self):
        with QSignalBlocker(self._table.selectionModel()):
            row = self._model.indexes.get(self._selected)
            if row is None:
                self._table.clearSelection()
            else:
                self._table.selectRow(row)

    def _filter(self):
        query = self._query.text().casefold()
        rows = (c for c in self._track.cues if c.language == self._language and query in c.text.casefold())
        with QSignalBlocker(self._table.selectionModel()):
            self._model.refresh(rows)
        self._sync_row()
        problems = {p for cue in self._model.rows for p in self._track.issues.get(cue.id, ())}
        self._summary.setText(tr(self, "media.cueStat", count=len(self._model.rows), issues=len(problems)))
        self._buttons["cueNext"].setEnabled(bool(self._track.problems))

    def _picked(self, index):
        if index.isValid() and not self.select_cue(self._model.rows[index.row()].id, notify=True):
            self._sync_row()

    def next_issue(self):
        if not self._track.problems or self._blocked():
            return False
        targets = sorted((c.start, c.id) for c in self._track.cues if c.id in self._track.issues)
        keys = [key for _, key in targets]
        key = keys[(keys.index(self._selected)+1) % len(keys)] if self._selected in keys else keys[0]
        c = self._track.by_id[key]
        self._query.clear()
        if c.language != self._language:
            self.set_locale(c.language)
        return self.select_cue(key, notify=True, origin="issue")

    def _load(self):
        self._loading = True
        self._inherit_choice.hide()
        self._dirty = self._changed = False
        c = self.selected()
        self._body.setPlainText(c.text if c else "")
        self._body.setToolTip(c.text if c else "")
        self._start.setText(str(c.start) if c else "")
        self._end.setText(str(c.end) if c else "")
        self._loading = False
        self._update_buttons()
        self._info_text()

    def _update_buttons(self):
        c = self.selected()
        edit = bool(c and not c.locked and not self._session.pending)
        for w in (self._body, self._start, self._end):
            w.setReadOnly(not edit)
        for key in ("cueSave", "cueReload", "split", "remove", "cueAlign", "cueJoin"):
            self._buttons[key].setEnabled(edit and not self._body.composing and
                                          (key not in ("remove", "cueAlign", "cueJoin") or not self._dirty)
                                          and (key not in ("cueAlign", "cueJoin") or bool(self._track.next(c.id))))
        self._buttons["cueAdd"].setEnabled(bool(self._language and not self._blocked()))

    def _blocked(self):
        return bool(self._body.composing or self._dirty or self._session.pending)

    def _ime(self, composing):
        self._update_buttons()
        self.composing_changed.emit(composing)

    def _edited(self):
        if self._loading:
            return
        self._dirty = True
        self._info_text()
        self._update_buttons()
        self._render()
        self._report()

    def _info_text(self):
        count = len(grapheme_boundaries(self._body.toPlainText()))-1
        try:
            seconds = float((int(self._end.text())-int(self._start.text()))/self._track.clock.rate)
        except ValueError:
            seconds = 0
        self._info.setText(tr(self, "media.cueInfo", count=count, duration=f"{seconds:.2f}",
                              speed=f"{count/seconds:.1f}" if seconds > 0 else "—"))

    def _render(self):
        self._lane.redraw()
        text = " / ".join(c.text for c in self._current())
        self._picture.setAccessibleName(tr(self, "media.cueActive", text=text) if text else tr(self, "media.cueSilent"))
        self._picture.redraw()

    def problem_text(self, issue):
        if issue.rule == "overlap":
            return tr(self, "media.cueConflict", ids=" / ".join(issue.ids), frames=issue.actual,
                      seconds=f"{float(issue.actual/self._track.clock.rate):.3g}")
        return tr(self, "media.cueRule", id=issue.ids[0], rule=tr(self, "media.cue"+issue.rule.title()),
                  actual=f"{issue.actual:.5g}", limit=issue.limit)

    def _conflicts(self, problems):
        if problems != self._problems:
            self._problems = tuple(problems)
            self.conflict_found.emit(self._problems)

    def _report(self, message=""):
        if self._changed and self.selected():
            self._body.setToolTip(self.selected().text)
            message = tr(self, "media.cueChanged")+"  ·  "+self.selected().text
        if not message and self._session.pending:
            message = tr(self, "media.pending")
        if not message and self._problems:
            specific = next((p for p in self._problems if self._selected in p.ids), self._problems[0])
            message = self.problem_text(specific)
        if not message:
            message = tr(self, "media.cueDraft" if self._dirty else "media.cueReady")
        self._status.setText(str(message))
        self._status.setToolTip(str(message))
        self._status.setAccessibleName(str(message))

    def _error(self, exc):
        code = getattr(exc, "code", "")
        problem = getattr(exc, "target", None)
        if hasattr(problem, "rule"):
            self._conflicts((problem,))
            self._report(self.problem_text(problem))
        else:
            key = {"locked": "locked", "grapheme": "cueCombine", "inherit": "cueInherit",
                   "anchor": "cueAnchor", "short": "cueShort"}.get(code, "invalid")
            self._report(tr(self, "media."+key))

    def _validate_anchors(self, edit):
        if self._sequence is None:
            return
        for c in edit.after:
            if c.id not in edit.targets or c.owner is None:
                continue
            clip = self._sequence.clip_map.get(c.owner)
            if clip is None or not clip.contains(c.pin):
                self._await_anchor = edit
                self.anchor_requested.emit(edit)
                raise EditConflict("anchor", c.id)

    def reanchor(self, operation_id, anchors):
        """宿主确认跨镜头的归属。anchors 为 ID 到 (owner, pin)，固定时使用 (None, None)。"""
        e = self._await_anchor
        if e is None or operation_id != e.operation_id or self._blocked():
            return False
        self._await_anchor = None
        if anchors is None:
            self._report()
            return False
        changes = [replace(c, owner=anchors[c.id][0], pin=anchors[c.id][1],
                           version=self._track.by_id[c.id].version) for c in e.after if c.id in e.targets]
        return self._request(self._track.change, "anchor", changes)

    def _request(self, func, *args, **kwargs):
        if self._body.composing or self._session.pending:
            return False
        try:
            edit = func(*args, **kwargs)
            self._validate_anchors(edit)
            return self._submit(edit)
        except ValueError as exc:
            self._error(exc)
            return False

    def _submit(self, edit):
        if edit.before == edit.after:
            self._conflicts(self._track.problems)
            self._session.cancel()
            self._report()
            return False
        self._conflicts(edit.context["problems"])
        if not self._session.submit(edit):
            self._report()
            return False
        return True

    def _publish(self, edit):
        self._update_buttons()
        self._report()
        self.cue_edit_requested.emit(edit)

    def reject_edit(self, operation_id, reason):
        if self._session.reject(operation_id, reason):
            self._conflicts(self._track.problems)
            self._update_buttons()
            self._report(reason)
            self._render()
            return True
        return False

    def reload(self):
        if self._body.composing or self._session.pending:
            return
        self._load()
        self._conflicts(self._track.problems)
        self._render()
        self._report()

    def _save(self):
        c = self.selected()
        if not c or self._body.composing:
            return False

        def candidate():
            a, b = int(self._start.text()), int(self._end.text())
            timing = self._track.trim(c.id, a, b, linked=self._link.isChecked(), preview=True)
            changes = [replace(item, text=self._body.toPlainText() if item.id == c.id else item.text,
                               version=self._track.by_id[item.id].version)
                       for item in timing.after if item.id in timing.targets]
            return self._track.change("save", changes)
        return self._request(candidate)

    def _new(self):
        if not self._blocked() and self._language:
            a = self._position
            c = CaptionCue(identity(), self._language, a, a+self._track.policy.min_frames, "")
            return self._request(self._track.change, "create", (c,))

    def _remove(self):
        if not self._blocked() and self.selected():
            return self._request(self._track.change, "remove", (), remove=(self._selected,))

    def _split(self):
        return self._request(self._track.split, self._selected, self._position, self._body.offset(),
                             text=self._body.toPlainText())

    def _join(self):
        if self._blocked() or not self.selected():
            return False
        a, b = self.selected(), self._track.next(self._selected)
        if b and (a.owner, a.style) != (b.owner, b.style):
            self._inherit_choice.set_current(0, emit=False, animate=False)
            self._inherit_choice.show()
            self._report(tr(self, "media.cueInherit"))
            return False
        return self._request(self._track.merge, self._selected)

    def _take_side(self, index):
        if index and not self._blocked():
            self._inherit_choice.hide()
            self._request(self._track.merge, self._selected, inherit="left" if index == 1 else "right")

    def _align(self):
        if not self._blocked():
            return self._request(self._track.align_next, self._selected)
