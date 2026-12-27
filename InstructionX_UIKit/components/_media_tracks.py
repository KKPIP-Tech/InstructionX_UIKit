# -*- coding: utf-8 -*-
"""多轨原生编辑工具栏和时间轴的受控事务。"""

from dataclasses import replace
from math import floor

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr
from ..media._rows import ToolRow
from ..media.edits import EditSession
from ..media.source_audio import AudioChange
from ..media.planning import EditPolicy, plan_edit
from ..media.sequence import EditConflict, SequenceIndex
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .line_edit import LineEdit


class TrackTools(QWidget):
    """策略、选区与宿主回执。编辑面板独立于图元和轨道虚拟化。"""

    actions = ("split", "backOne", "forthOne", "move", "trimIn", "trimOut", "roll", "slip",
               "pin", "detach", "pack", "lockTrack", "muteTrack", "soloTrack", "erase",
               "expandAudio", "audioIn", "audioOut", "audioDetach", "audioLink", "audioSync",
               "audioCollect", "audioGain", "audioOffset", "audioMute")

    def __init__(self, owner):
        super().__init__(owner)
        self.owner, self.sequence, self.index = owner, None, None
        self.selected = self.track = None
        self.policy = EditPolicy()
        self.tolerance = 6
        self.readonly = False
        self.links = True
        self.collapsed = set()
        self.session = EditSession(self)
        self.session.previewed.connect(owner.edit_previewed)
        self.session.requested.connect(self._publish)
        self.session.rejected.connect(owner.edit_rejected)
        self.session.cancelled.connect(owner.edit_cancelled)
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(T("layout.inline.gap"))
        row = self._row()
        self.checks = {}
        for name in ("magnetic", "follow", "snap", "links"):
            check = CheckBox(parent=self)
            bind_text(check, "media."+name)
            row.addWidget(check)
            self.checks[name] = check
            check.setChecked(name == "links")
            check.toggled.connect(self._switch)
        row.addStretch(1)
        self._remove = ComboBox(parent=self)
        bind_text(self._remove, "media.deleteMode", "accessibleName")
        self._remove.activated.connect(self._switch)
        row.addWidget(self._remove)
        self._mark = Button(parent=self, variant="primary")
        bind_text(self._mark, "media.addMark")
        self._mark.clicked.connect(self._add_marker)
        row.addWidget(self._mark)
        self._review = Button(parent=self)
        bind_text(self._review, "media.review")
        self._review.clicked.connect(self._show_review)
        row.addWidget(self._review)
        row = self._row()
        self._action = ComboBox(parent=self)
        self._value = LineEdit("1", parent=self)
        self._value.setMaximumWidth(T("layout.control.h.md")*4)
        self._tracks = ComboBox(parent=self)
        self._tracks.setMaximumWidth(T("layout.control.h.md")*6)
        self._group = ComboBox(parent=self)
        self._group.setMaximumWidth(T("layout.control.h.md")*5)
        self._apply = Button(parent=self)
        self._cancel = Button(parent=self)
        for child, key in ((self._action, "edit"), (self._value, "framesDelta"), (self._tracks, "target"),
                           (self._group, "audioGroup")):
            row.addWidget(child, 1)
            bind_text(child, "media."+key, "accessibleName")
            bind_text(child, "media."+key, "toolTip")
        for child, key in ((self._apply, "apply"), (self._cancel, "cancel")):
            row.addWidget(child)
            bind_text(child, "media."+key)
        self._apply.clicked.connect(self._execute)
        self._cancel.clicked.connect(owner.cancel_gesture)
        self._info = QLabel(self)
        self._info.setTextFormat(Qt.PlainText)
        self._info.setWordWrap(True)
        set_font(self._info, "sm")
        self.layout_box.addWidget(self._info)
        self.retranslate()

    def _row(self):
        row = ToolRow(self)
        self.layout_box.addWidget(row)
        return row

    def retranslate(self):
        i = self._action.currentIndex()
        self._action.set_items([tr(self, "media."+k) for k in self.actions])
        self._action.setCurrentIndex(max(0, i))
        self._remove.set_items([tr(self, "media."+k) for k in ("keep", "cascade", "gap")])
        self.sync_policy()
        self.describe()

    def _switch(self):
        self.owner.cancel_gesture()
        self.links = self.checks["links"].isChecked()
        self.policy = replace(self.policy, **{k: self.checks[k].isChecked()
                                            for k in ("magnetic", "follow", "snap")},
                              remove=("keep", "cascade", "gap")[self._remove.currentIndex()])
        self.owner.policy_changed.emit(self.policy)
        self.owner.viewport().redraw()

    def sync_policy(self):
        for k, widget in self.checks.items():
            with QSignalBlocker(widget):
                widget.setChecked(self.links if k == "links" else getattr(self.policy, k))
        self._remove.setCurrentIndex(("keep", "cascade", "gap").index(self.policy.remove))

    def load(self, sequence, operation_id, reset, readonly):
        if not self.session.sync(sequence.revision, operation_id=operation_id, reset=reset):
            return False
        self.owner.viewport().cancel()
        if reset or self.sequence is None or sequence.tracks is not self.sequence.tracks:
            self._tracks.clear()
            for t in sequence.tracks:
                self._tracks.addItem(t.title or t.id, t.id)
        self.sequence, self.index = sequence, SequenceIndex(sequence, previous=None if reset else self.index)
        self.readonly = bool(readonly)
        if reset or self.selected not in sequence.clip_map:
            self.selected = None
        if reset or self.track not in sequence.track_map:
            self.track = sequence.tracks[0].id if sequence.tracks else None
        self._tracks.setCurrentIndex(self._tracks.findData(self.track))
        self._groups()
        self.collapsed.intersection_update(sequence.track_map)
        self.describe()
        return True

    def _groups(self):
        previous = self._group.currentData()
        self._group.clear()
        c = self.sequence.clip_map.get(self.selected)
        if c:
            for part in c.audio:
                self._group.addItem(" + ".join(map(str, part.channels)), part.id)
        self._group.setCurrentIndex(max(0, self._group.findData(previous)))
        self._group.setVisible(self._group.count() > 1)

    def select(self, key, track=None):
        if key is not None and key not in self.sequence.clip_map:
            return False
        self.selected = key
        if key:
            self.track = self.sequence.clip_map[key].track_id
        elif track is not None:
            self.track = track
        self._tracks.setCurrentIndex(self._tracks.findData(self.track))
        self.describe()
        self.owner.viewport().redraw()
        self._groups()
        self.owner.selection_changed.emit(key)
        return True

    def describe(self, edit=None):
        if self.sequence is None:
            return
        v = self.owner
        editing = not self.readonly and not self.session.pending
        self._mark.setEnabled(editing)
        self._apply.setEnabled(editing)
        notes = [tr(v, "media.trackInfo", rows=len(self.index.lanes), items=len(self.sequence.clip_map))]
        if self.selected:
            c = self.sequence.clip_map[self.selected]
            notes.append(tr(v, "media.selection", name=c.title or c.id))
        if edit:
            notes.append(tr(v, "media.editDetail", count=len(edit.targets), fixed=len(edit.context["fixed"])))
        if self.session.pending:
            notes.append(tr(v, "media.pending"))
        if self.readonly:
            notes.append(tr(v, "media.readonly"))
        self._info.setText("  ·  ".join(notes))
        v.viewport().setAccessibleDescription(self._info.text())

    def _publish(self, edit):
        self.describe(edit)
        if edit.kind in ("marker", "marker_remove"):
            self.owner.marker_edit_requested.emit(edit)
        self.owner.edit_requested.emit(edit)

    def conflict(self, error, *, notify=True):
        code = error.code
        if code == "source":
            code = "sourceLimit"
        if code not in ("sourceLimit", "locked", "overlap", "anchor", "span", "missing", "cut",
                        "edge", "duration", "bounds", "cycle", "readonly", "sync"):
            code = "invalid"
        c = self.sequence.clip_map.get(error.target)
        name = c.title or c.id if c else (error.target or "—")
        if c:
            name += "  "+self.owner._clock.timecode(c.start)
        message = tr(self, "media.blocked", target=name, reason=tr(self, "media."+code))
        self._info.setText(message)
        if notify:
            self.owner.edit_rejected.emit(error, message)

    def compute(self, action, key, **kwargs):
        if self.readonly:
            raise EditConflict("readonly", key)
        rate = self.sequence.frame_rate
        # 一帧可能跨几十个逻辑像素。不能向上取整而越过宿主给定的屏幕容差。
        tolerance = floor(self.tolerance*self.owner.time_window().duration*rate/self.owner.viewport().span())
        policy = kwargs.pop("policy", replace(self.policy, tolerance=tolerance))
        return plan_edit(self.sequence, action, key, policy=policy, playhead=self.owner.position(), **kwargs)

    def invoke(self, action, key, **kwargs):
        if self.session.pending:
            return None
        try:
            edit = self.compute(action, key, **kwargs)
        except EditConflict as error:
            self.conflict(error)
            return None
        if edit and self.session.submit(edit):
            return edit
        return None

    def _show_review(self):
        self.owner.set_review_visible(not self.owner.review_visible())

    def _add_marker(self):
        self.owner.add_marker()

    def _execute(self):
        k = self.actions[self._action.currentIndex()]
        c = self.sequence.clip_map.get(self.selected)
        track = self.sequence.track_map.get(self.track)
        frame = self.owner.position()
        if k in ("lockTrack", "muteTrack", "soloTrack") and track:
            name = {"lockTrack": "locked", "muteTrack": "muted", "soloTrack": "solo"}[k]
            self.invoke("track", track.id, value=replace(track, **{name: not getattr(track, name)}))
        elif k == "pack":
            self.invoke("pack", self.track)
        elif not c:
            self.conflict(EditConflict("missing"))
        elif k == "expandAudio":
            self.owner.set_audio_expanded(c.track_id, c.track_id not in self.owner.viewport().lanes.expanded)
        elif k.startswith("audio"):
            self._audio_action(c, k)
        elif k == "split":
            self.invoke("split", c.id, frame=frame)
        elif k in ("backOne", "forthOne"):
            self.invoke("nudge", c.id, delta=-1 if k == "backOne" else 1)
        elif k == "erase":
            self.invoke("delete", c.id)
        elif k == "detach":
            self.invoke("connect", c.id)
        elif k == "pin":
            choices = [item for item in self.sequence.clips if item.id != c.id
                       and item.contains(frame) and self.sequence.track_map[item.track_id].story]
            if len(choices) == 1:
                self.invoke("connect", c.id, owner=choices[0].id, pin=frame)
            else:
                self.conflict(EditConflict("anchor", c.id))
        else:
            try:
                n = int(self._value.text())
            except ValueError:
                self.conflict(EditConflict("invalid", c.id))
                return
            if k == "move":
                self.invoke("move", c.id, delta=n-c.start, track_id=self._tracks.currentData(),
                            policy=replace(self.policy, snap=False))
            else:
                self.invoke({"trimIn": "trim_in", "trimOut": "trim_out"}.get(k, k), c.id, delta=n)

    def _audio_action(self, c, key):
        part = next((x for x in c.audio if x.id == self._group.currentData()), None)
        if not part:
            self.conflict(EditConflict("missing", c.id))
            return
        try:
            if key == "audioDetach":
                change = AudioChange("detach", part.id, track_id=self._tracks.currentData())
            elif key == "audioLink":
                change = AudioChange("link", part.id, not part.linked)
            elif key == "audioMute":
                change = AudioChange("mute", part.id, not part.muted)
            elif key in ("audioCollect", "audioSync"):
                change = AudioChange("collect" if key == "audioCollect" else "resync", part.id)
            elif key in ("audioGain", "audioOffset"):
                change = AudioChange("gain", part.id, float(self._value.text())) if key == "audioGain" else (
                    AudioChange("offset", part.id, int(self._value.text())))
            else:
                delta = int(self._value.text())
                bounds = (part.lo+delta, part.hi) if key == "audioIn" else (part.lo, part.hi+delta)
                change = AudioChange("range", part.id, bounds)
            self.invoke("audio", c.id, value=change)
        except ValueError:
            self.conflict(EditConflict("invalid", c.id))
