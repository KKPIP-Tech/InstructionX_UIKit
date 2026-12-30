# -*- coding: utf-8 -*-
"""按快照导出。面板不碰文件系统，不创建编码线程，也不根据预览时钟猜测进度。"""

from dataclasses import replace

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..media._accessibility import _announce
from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media.exporting import ExportCapability, ExportPreview, ExportProject, ExportQueue, ExportSpec
from ..media.sequence import EditConflict
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .line_edit import LineEdit
from .media_video import VideoViewer
from .progress_bar import ProgressBar
from .segmented import SegmentedControl


def _label(parent, key=None):
    widget = QLabel(parent)
    widget.setTextFormat(Qt.PlainText)
    if key:
        bind_text(widget, "media."+key)
    return widget


def _button(parent, key, primary=False):
    action = Button(parent=parent, variant="primary" if primary else "default")
    bind_text(action, "media."+key)
    return action


def _box(parent, key):
    widget = ComboBox(parent=parent)
    widget.setMinimumWidth(74)
    widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    bind_text(widget, "media."+key, "accessibleName")
    bind_text(widget, "media."+key, "toolTip")
    return widget


def _check(parent, key):
    widget = CheckBox(parent=parent)
    bind_text(widget, "media."+key)
    return widget


class _Jobs(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.current = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(T("layout.inline.gap"))
        bar = ToolRow(self)
        self.picker = _box(self, "exportJobs")
        self.picker.activated.connect(self._select)
        self.state = _label(self)
        self.progress = ProgressBar(parent=self, show_info=False, size="sm")
        self.progress.setMinimumWidth(54)
        bind_text(self.progress, "media.exportJobs", "accessibleName")
        self.eta = _label(self)
        self.cancel = _button(self, "cancel")
        self.retry = _button(self, "retry")
        self.locate = _button(self, "exportLocate")
        self.log = _button(self, "exportLog")
        self.cancel.clicked.connect(self._cancel)
        self.retry.clicked.connect(self._retry)
        self.locate.clicked.connect(self._locate)
        self.log.clicked.connect(self._log)
        bar.addWidget(self.picker, 2)
        bar.addWidget(self.state)
        bar.addWidget(self.progress, 1)
        bar.addWidget(self.eta)
        for w in (self.cancel, self.retry, self.locate, self.log):
            bar.addWidget(w)
        root.addWidget(bar)
        self.detail = _label(self)
        self.detail.setWordWrap(True)
        root.addWidget(self.detail)
        self.hide()

    def _select(self, index):
        self.current = self.picker.itemData(index)
        self.refresh()

    def _cancel(self):
        self.owner.cancel_job(self.current)

    def _retry(self):
        self.owner.retry_job(self.current)

    def _locate(self):
        job = self.owner.jobs().get(self.current)
        if job and job.state == "completed" and job.file:
            self.owner.locate_requested.emit(job)

    def _log(self):
        job = self.owner.jobs().get(self.current)
        if job:
            self.owner.log_requested.emit(job)

    def schedule(self):
        if not self.timer.isActive() and not self.owner._paused:
            self.timer.start(16)

    def describe(self, job):
        return tr(self, "media.exportJob", id=job.id, file=job.spec.filename, rev=job.spec.revision)

    def refresh(self):
        self.timer.stop()
        v, queue = self.owner, self.owner._queue
        self.setVisible(bool(queue.jobs))
        if not queue.jobs:
            self.current = None
            self.picker.clear()
            return
        if self.current not in queue.jobs:
            self.current = next(reversed(queue.jobs))
        if self.picker.count() != len(queue.jobs) or self.picker.findData(self.current) < 0:
            self.picker.clear()
            for item in reversed(queue.jobs.values()):
                self.picker.addItem(self.describe(item), item.id)
        self.picker.setCurrentIndex(self.picker.findData(self.current))
        job = queue.jobs[self.current]
        self.picker.setToolTip(self.describe(job))
        text = tr(self, "media.export"+job.state.title())
        if self.current in queue.cancelling:
            text = tr(self, "media.exportCancelPending")
        if job.progress is not None:
            text += f"   {job.progress:.0%}"
            self.progress.setValue(round(job.progress*100))
        self.progress.setVisible(job.progress is not None)
        self.state.setText(text)
        self.eta.setVisible(not job.terminal)
        self.eta.setText(tr(self, "media.exportTimeUnknown") if job.remaining is None
                         else tr(self, "media.exportEta", n=round(job.remaining)))
        self.cancel.setVisible(not job.terminal)
        self.cancel.setEnabled(self.current not in queue.cancelling)
        self.retry.setVisible(job.state == "failed")
        self.retry.setEnabled(not queue.checking and not queue.pending and len(queue.jobs) < queue.capacity)
        self.log.setVisible(bool(job.log))
        self.locate.setVisible(job.state == "completed" and bool(job.file))
        details = [s for s in (job.phase, job.reason, job.file) if s]
        if v._project and v._project.revision != job.spec.revision:
            details.append(tr(self, "media.exportRevision", rev=v._project.revision))
        self.detail.setText("   ·   ".join(details))
        self.detail.setVisible(bool(details))


class ExportPanel(QWidget):
    """完整输出草稿、异步宿主预检与版本化任务列表。"""

    browse_requested = Signal(str)
    relink_requested = Signal(object)
    timeline_requested = Signal()
    preview_requested = Signal(object)
    preview_cancelled = Signal(object)
    preflight_requested = Signal(object)
    export_requested = Signal(object)
    cancel_requested = Signal(int, int)
    retry_requested = Signal(int, object)
    query_requested = Signal(str)
    locate_requested = Signal(object)
    log_requested = Signal(object)
    job_changed = Signal(object)
    _ranges = ("sequence", "marked", "selection")
    _modes = ("off", "burn", "embed", "sidecar")
    _labels = {"filename": "exportFile", "directory": "exportDirectory", "overwrite": "exportOverwrite",
               "video": "video", "audio": "audio", "subtitles": "exportCaptions", "container": "exportContainer"}

    def __init__(self, parent=None, *, backend="auto", capacity=512):
        super().__init__(parent)
        self._project = self._preset = self._preview = None
        self._presets, self._capabilities, self._device = (), (), ""
        self._range, self._last = "sequence", False
        self._use_video = self._use_audio = self._allow_overwrite = self._paused = False
        self._queue = ExportQueue(capacity)
        self._profile_values = {}
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._request_preview)
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self.query_pending)
        self._timeout.setInterval(15000)
        root = QVBoxLayout(self)
        root.setSpacing(T("layout.gutter"))
        root.setContentsMargins(0, 0, 0, 0)
        top = ToolRow(self)
        self._title = _label(self, "exportTitle")
        set_font(self._title, "title.sm", "semibold")
        self._version = _label(self)
        self._ranges_bar = SegmentedControl(parent=self)
        bind_text(self._ranges_bar, "media.exportRange", "accessibleName")
        self._ranges_bar.currentChanged.connect(self._pick_range)
        top.addWidget(self._title)
        top.addWidget(self._version, 1)
        top.addWidget(self._ranges_bar)
        root.addWidget(top)
        self._body = QHBoxLayout()
        self._body.setSpacing(T("layout.gutter"))
        root.addLayout(self._body, 1)
        self._form, self._result = QWidget(self), QWidget(self)
        self._body.addWidget(self._form, 11)
        self._body.addWidget(self._result, 9)
        self._fields = {}
        form = QGridLayout(self._form)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(T("layout.inline.gap"))
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        self._filename = LineEdit(parent=self._form)
        self._folder = LineEdit(parent=self._form)
        self._browse = _button(self._form, "exportBrowse")
        self._browse.clicked.connect(self._choose_path)
        self._filename.textChanged.connect(self._path_changed)
        self._folder.textChanged.connect(self._path_changed)
        self._video, self._audio = _check(self._form, "video"), _check(self._form, "audio")
        self._replace = _check(self._form, "exportOverwrite")
        self._replace.toggled.connect(self._changed)
        self._video.toggled.connect(self._enabled)
        self._audio.toggled.connect(self._enabled)
        self._options = {}
        rows = (("preset", "exportPreset", 0, 0), ("device", "exportDevice", 0, 2),
                ("container", "exportContainer", 4, 0), ("codec", "exportCodec", 4, 2),
                ("size", "exportSize", 5, 0), ("frame_rate", "exportRate", 5, 2),
                ("mode", "exportMode", 6, 0), ("bitrate", "exportBitrate", 6, 2),
                ("color", "exportColor", 7, 0), ("audio", "audio", 8, 0),
                ("language", "exportLanguage", 9, 0), ("subtitles", "exportCaptions", 9, 2))
        for key, name, row, col in rows:
            label = _label(self._form, name)
            box = _box(self._form, name)
            box.setProperty("profileField", key)
            box.activated.connect(self._pick_field)
            self._options[key] = box
            label.setBuddy(box)
            form.addWidget(label, row, col)
            form.addWidget(box, row, col+1, 1, 3 if key in ("audio", "color") else 1)
        for field, name, i in ((self._filename, "exportFile", 1), (self._folder, "exportDirectory", 2)):
            label = _label(self._form, name)
            label.setBuddy(field)
            bind_text(field, "media."+name, "accessibleName")
            form.addWidget(label, i, 0)
            form.addWidget(field, i, 1, 1, 3 if i == 1 else 2)
        form.addWidget(self._browse, 2, 3)
        flags = QHBoxLayout()
        for w in (self._video, self._audio, self._replace):
            flags.addWidget(w)
        flags.addStretch()
        form.addLayout(flags, 3, 0, 1, 4)
        form.setRowStretch(10, 1)
        self._fields.update(filename=self._filename, directory=self._folder, overwrite=self._replace,
                            video=self._options["codec"], streams=self._video, service=self._options["device"],
                            subtitles=self._options["subtitles"], audio=self._options["audio"])
        side = QVBoxLayout(self._result)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(T("layout.inline.gap"))
        self._viewer = VideoViewer(self._result, controls=False, backend=backend)
        self._viewer.setMinimumHeight(112)
        self._viewer.installEventFilter(self)
        side.addWidget(self._viewer, 1)
        self._preview_bar = SegmentedControl(parent=self._result)
        bind_text(self._preview_bar, "media.exportPreview", "accessibleName")
        self._preview_bar.currentChanged.connect(self._pick_preview)
        side.addWidget(self._preview_bar)
        self._summary, self._estimate = _label(self._result), _label(self._result)
        for w in (self._summary, self._estimate):
            w.setWordWrap(True)
            side.addWidget(w)
        buttons = QHBoxLayout()
        self._enqueue = _button(self._result, "exportQueue")
        self._now = _button(self._result, "exportNow", True)
        self._enqueue.clicked.connect(self._enqueue_job)
        self._now.clicked.connect(self._start_job)
        buttons.addWidget(self._enqueue)
        buttons.addWidget(self._now)
        side.addLayout(buttons)
        notices = QHBoxLayout()
        self._message = _label(self)
        self._message.setWordWrap(True)
        self._timeline, self._relink = _button(self, "timeline"), _button(self, "relink")
        self._query = _button(self, "exportQuery")
        self._timeline.clicked.connect(self.timeline_requested)
        self._relink.clicked.connect(self._request_relink)
        self._query.clicked.connect(self.query_pending)
        notices.addWidget(self._message, 1)
        notices.addWidget(self._timeline)
        notices.addWidget(self._relink)
        notices.addWidget(self._query)
        root.addLayout(notices)
        self._jobs = _Jobs(self)
        root.addWidget(self._jobs)
        watch(self)
        self._retranslate()

    def _retranslate(self):
        self._ranges_bar.set_items([tr(self, "media.export"+s.title()) for s in self._ranges], emit=False)
        self._preview_bar.set_items([tr(self, "media.exportFirst"), tr(self, "media.exportLast")], emit=False)
        self._preview_bar.set_current(int(self._last), emit=False, animate=False)
        self._jobs.picker.clear()
        self._refresh(keep_check=True)

    def _arrange(self):
        narrow = self.width() < 692
        self._title.setVisible(self.width() >= 434)
        self._version.setVisible(self.width() >= 610)
        self._body.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        show = not narrow and self._use_video
        self._viewer.setVisible(show)
        self._preview_bar.setVisible(show)
        if not show:
            self._cancel_preview()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def eventFilter(self, watched, event):
        if (watched is getattr(self, "_viewer", None) and
                event.type() in (QEvent.Resize, QEvent.DevicePixelRatioChange, QEvent.Show)):
            self._schedule_preview()
        return super().eventFilter(watched, event)

    def set_project(self, project):
        if project is not None and not isinstance(project, ExportProject):
            raise TypeError("请传入 ExportProject")
        if project and self._project and project.id == self._project.id and project.revision < self._project.revision:
            return False
        self._project = project
        self._refresh()
        return True

    def set_presets(self, presets, *, current=None):
        presets = tuple(presets)
        if len({p.id for p in presets}) != len(presets):
            raise EditConflict("duplicate")
        if current is not None and current not in {p.id for p in presets}:
            raise EditConflict("preset")
        self._presets = presets
        if presets:
            self.select_preset(current if current is not None else presets[0].id)
        else:
            self._preset = None
            self._use_audio = self._use_video = False
            self._refresh()

    def select_preset(self, key):
        preset = next((p for p in self._presets if p.id == key), None)
        if preset is None:
            return False
        self.set_profile(preset)
        return True

    def set_profile(self, preset):
        self._preset = preset
        self._use_video, self._use_audio = preset.video is not None, preset.audio is not None
        self._refresh()

    def set_capabilities(self, capabilities, *, device=None, allow_overwrite=False):
        caps = tuple(capabilities)
        if not all(isinstance(c, ExportCapability) for c in caps):
            raise TypeError("请传入 ExportCapability")
        self._capabilities, self._allow_overwrite = caps, allow_overwrite
        self._device = device if device is not None else caps[0].device if caps else ""
        with QSignalBlocker(self._replace):
            self._replace.setChecked(False)
        self._refresh()

    def set_destination(self, directory, filename, *, overwrite=False):
        with QSignalBlocker(self._folder), QSignalBlocker(self._filename), QSignalBlocker(self._replace):
            self._folder.setText(directory)
            self._filename.setText(filename)
            self._replace.setChecked(overwrite and self._allow_overwrite)
        self._changed()

    def _path_changed(self):
        with QSignalBlocker(self._replace):
            self._replace.setChecked(False)
        self._changed()

    def _choose_path(self):
        self.browse_requested.emit(self._folder.text())

    def _pick_range(self, index):
        self.set_range(self._ranges[index])

    def set_range(self, kind):
        if kind not in self._ranges:
            raise ValueError("未知输出范围")
        self._range = kind
        self._refresh()

    def _pick_preview(self, index):
        self._last = bool(index)
        self._schedule_preview()

    def _span(self):
        return getattr(self._project, self._range) if self._project else None

    def _cancel_preview(self):
        self._preview_timer.stop()
        if self._preview is not None:
            old, self._preview = self._preview, None
            self.preview_cancelled.emit(old)
            self._viewer.clear()

    def _schedule_preview(self):
        if not self._paused and self.isVisible():
            self._preview_timer.start(24)

    def _request_preview(self):
        span = self._span()
        if not span or self._paused or not self._viewer.isVisible():
            self._cancel_preview()
            return
        dpr, target = self._viewer.devicePixelRatioF(), self._viewer.viewport().size()
        size = max(1, round(target.width()*dpr)), max(1, round(target.height()*dpr))
        frame = span[1]-1 if self._last else span[0]
        req = ExportPreview(self._project.id, self._project.revision, frame, size)
        if self._preview and replace(req, request_id=self._preview.request_id) == self._preview:
            return
        self._cancel_preview()
        self._preview = req
        self._viewer.setAccessibleDescription(tr(self, "media.exportPreviewLabel", n=frame))
        self.preview_requested.emit(req)

    def set_preview(self, request, frame):
        span = self._span()
        if (not span or not request or request != self._preview or self._paused or not self._viewer.isVisible()
                or request.project != self._project.id or request.revision != self._project.revision
                or request.frame != (span[1]-1 if self._last else span[0])):
            return False
        return self._viewer.set_frame(frame)

    def _enabled(self):
        self._use_video, self._use_audio = self._video.isChecked(), self._audio.isChecked()
        caps = [c for c in self._capabilities if c.device == self._device and c.container == self._preset.container]
        for key, enabled in (("video", self._use_video), ("audio", self._use_audio)):
            if enabled and not getattr(self._preset, key):
                values = [p for c in caps for p in getattr(c, key)]
                if values:
                    self._preset = replace(self._preset, **{key: values[0]})
        self._refresh()

    def _fill(self, key, variants, chosen, label=str, *, enabled=True):
        box = self._options[key]
        values = list(dict.fromkeys(variants))
        invalid = chosen not in values and chosen is not None
        if invalid:
            values.insert(0, chosen)
        self._profile_values[key] = values
        box.clear()
        for i, value in enumerate(values):
            text = label(value)
            box.addItem(tr(self, "media.exportUnsupported", name=text) if i == 0 and invalid else text)
            box.setItemData(i, text, Qt.ToolTipRole)
        box.setCurrentIndex(values.index(chosen) if chosen in values else -1)
        box.setEnabled(enabled and bool(values))
        box.setToolTip(box.currentText())

    def _languages(self):
        return tuple(dict.fromkeys((self._project.languages if self._project else ())+
                                   tuple(lang for lang, _ in self._preset.subtitles)))

    def _populate(self):
        p = self._preset
        self._fill("preset", (x.id for x in self._presets), p.id if p else None,
                   lambda k: next((x.title for x in self._presets if x.id == k), k))
        self._fill("device", (c.device for c in self._capabilities), self._device,
                   lambda key: key or tr(self, "media.exportDevice"))
        caps = tuple(c for c in self._capabilities if c.device == self._device)
        self._fill("container", (c.container for c in caps), p.container if p else None)
        if not p:
            for key in ("codec", "size", "frame_rate", "mode", "bitrate", "color", "audio", "language", "subtitles"):
                self._fill(key, (), None)
            return
        profiles = [c for c in caps if c.container == p.container]
        videos = tuple(video for c in profiles for video in c.video)
        valid = list(videos)
        for field, label in (("codec", str), ("size", lambda size: f"{size[0]} × {size[1]}"),
                             ("frame_rate", lambda f: f"{float(f):.5g} fps"),
                             ("mode", str), ("bitrate", lambda b: f"{b/1000000:g} Mb/s" if b else "—"),
                             ("color", str)):
            current = getattr(p.video, field) if p.video else None
            self._fill(field, (getattr(v, field) for v in valid), current, label, enabled=self._use_video)
            if any(getattr(v, field) == current for v in valid):
                valid = [v for v in valid if getattr(v, field) == current]
        if self._use_video and p.video is not None:
            profiles = [c for c in profiles if p.video in c.video]
        self._fill("audio", (a for c in profiles for a in c.audio), p.audio, self._audio_label, enabled=self._use_audio)
        if self._use_audio and p.audio is not None:
            profiles = [c for c in profiles if p.audio in c.audio]
        languages = self._languages()
        old = self._options["language"].currentText()
        lang = old if old in languages else languages[0] if languages else None
        self._fill("language", languages, lang)
        modes = ("off", *(m for c in profiles for m in c.subtitles if m != "burn" or self._use_video))
        self._fill("subtitles", modes, dict(p.subtitles).get(lang, "off"),
                   lambda mode: tr(self, "media.export"+mode.title()), enabled=bool(lang))

    def _audio_label(self, a):
        return tr(self, "media.exportAudioInfo", codec=a.codec, rate=f"{a.sample_rate/1000:g}",
                  bitrate=f"{a.bitrate/1000:g} kb/s" if a.bitrate else "—", bus=a.bus, role=a.role, layout=a.layout,
                  order=", ".join(str(i) for i in a.channels))

    def _pick_field(self, index):
        key = self.sender().property("profileField")
        value = self._profile_values[key][index]
        p = self._preset
        if key == "preset":
            self.select_preset(value)
            return
        if key == "device":
            self._device = value
        elif key == "language":
            pass
        elif key == "subtitles":
            modes = dict(p.subtitles)
            modes[self._options["language"].currentText()] = value
            self._preset = replace(p, subtitles=tuple(modes.items()))
        elif key in ("container", "audio"):
            self._preset = replace(p, **{key: value})
        elif p and p.video:
            self._preset = replace(p, video=replace(p.video, **{key: value}))
        self._refresh()

    def export_spec(self, policy="queue"):
        project, p, span = self._project, self._preset, self._span()
        if not project or not span:
            raise EditConflict("range")
        if not p or self._use_video and not p.video or self._use_audio and not p.audio:
            raise EditConflict("service")
        preset = replace(p, video=p.video if self._use_video else None, audio=p.audio if self._use_audio else None)
        return ExportSpec(project.id, project.revision, project.rate, span, project.range_sources(span),
                          preset, self._folder.text(), self._filename.text(), self._replace.isChecked(),
                          policy, self._device)

    def _problems(self, spec):
        errors = list(spec.problems(self._capabilities, allow_overwrite=self._allow_overwrite))
        if self._project and self._project.id == spec.project and self._project.revision == spec.revision:
            errors.extend(("subtitles", lang) for lang, mode in spec.preset.subtitles
                          if mode != "off" and lang not in self._project.languages)
        return errors

    def _detail(self, code, value=None):
        if code in ("offline", "proxy"):
            return tr(self, "media.exportOriginal", id=value.id, a=value.span[0], b=value.span[1])
        if code in self._labels:
            return tr(self, "media.exportInvalid", field=tr(self, "media."+self._labels[code]))
        special = {"service": "NoHost", "range": "Empty", "exists": "Conflict", "unavailable": "Unavailable",
                   "capacity": "Capacity", "streams": "Streams", "writable": "NoWrite"}
        return tr(self, "media.export"+special[code]) if code in special else tr(self, "media.invalid")

    def _focus_problem(self, code):
        if code in ("offline", "proxy"):
            field = self._relink
        elif code in ("exists", "writable"):
            field = self._filename if code == "exists" else self._folder
        elif code == "range":
            field = self._timeline
        elif code == "video":
            field = next((self._options[k] for k in ("codec", "size", "frame_rate", "mode", "bitrate", "color")
                          if self._options[k].count() and self._options[k].currentText() !=
                          self._options[k].currentData(Qt.ToolTipRole)), self._options["codec"])
        else:
            field = self._fields.get(code, self._options["preset"])
        field.setFocus(Qt.OtherFocusReason)

    def _request_relink(self):
        if self._span():
            self.relink_requested.emit(tuple(s for s in self._project.range_sources(self._span())
                                             if s.proxy or not s.online))

    def _note(self, message):
        self._message.setText(message)
        self._message.setVisible(bool(message))
        self._message.setToolTip(message)

    def _refresh(self, *, keep_check=False):
        self._version.setText(tr(self, "media.exportRevision", rev=self._project.revision) if self._project else "")
        self._populate()
        p = self._preset
        for w, use, key in ((self._video, self._use_video, "video"), (self._audio, self._use_audio, "audio")):
            with QSignalBlocker(w):
                w.setChecked(use)
            w.setEnabled(bool(p and (getattr(p, key) or any(getattr(c, key) for c in self._capabilities))))
        self._replace.setVisible(self._allow_overwrite)
        for i in range(len(self._ranges)):
            self._ranges_bar.set_item_enabled(i, True)
        self._ranges_bar.set_current(self._ranges.index(self._range), animate=False, emit=False)
        for i, key in enumerate(self._ranges):
            self._ranges_bar.set_item_enabled(i, bool(getattr(self._project, key, None)))
        absent = [tr(self, "media.export"+key.title()) for key in self._ranges if not getattr(self._project, key, None)]
        self._ranges_bar.setToolTip(tr(self, "media.exportAbsent", items=", ".join(absent)) if absent else "")
        self._arrange()
        self._schedule_preview()
        self._jobs.refresh()
        self._changed(keep_check=keep_check)

    def _changed(self, *_, keep_check=False):
        if self._queue.checking and not keep_check:
            self._timeout.stop()
            self._queue.reject(self._queue.checking.operation_id)
        try:
            spec = self.export_spec()
            problems = self._problems(spec)
        except EditConflict as exc:
            spec, problems = None, [(exc.code, exc.target)]
        self._summary.setText(tr(self, "media.exportSummary", a=spec.span[0], b=spec.span[1]-1,
                                 n=spec.frames, s=f"{float(spec.duration):.4g}") if spec else "")
        self._estimate.setText(tr(self, "media.exportEstimate", mb=round(spec.estimate_mb))
                               if spec and spec.estimate_mb is not None else tr(self, "media.exportUncertain"))
        self._timeline.setVisible(not self._span())
        self._relink.setVisible(any(k in ("offline", "proxy") for k, _ in problems))
        self._note("   ·   ".join(dict.fromkeys(self._detail(k, item) for k, item in problems)))
        self._availability(ready=not problems)

    def _availability(self, ready=True):
        queue = self._queue
        waiting = queue.checking or queue.pending
        for w in (self._enqueue, self._now):
            w.setEnabled(bool(ready and not waiting and len(queue.jobs) < queue.capacity))
        self._query.setVisible(bool(queue.pending))
        if waiting:
            self._note(tr(self, "media.exportChecking" if queue.checking else "media.exportAwaiting"))
        elif len(queue.jobs) == queue.capacity:
            self._note(tr(self, "media.exportCapacity"))
        self._jobs.retry.setEnabled(not waiting and len(queue.jobs) < queue.capacity)

    def _enqueue_job(self):
        self.submit("queue")

    def _start_job(self):
        self.submit("now")

    def submit(self, policy="queue"):
        try:
            spec = self.export_spec(policy)
        except EditConflict as exc:
            self._note(self._detail(exc.code))
            self._focus_problem(exc.code)
            return None
        return self._check(spec)

    def _check(self, spec, retry_of=None):
        if self._queue.pending or self._queue.checking:
            return None
        if problems := self._problems(spec):
            code, value = problems[0]
            self._note(self._detail(code, value))
            self._focus_problem(code)
            return None
        try:
            req = self._queue.check(spec, retry_of=retry_of)
        except EditConflict as exc:
            self._note(self._detail(exc.code))
            return None
        self._availability()
        self._timeout.start()
        self.preflight_requested.emit(req)
        return req

    def set_preflight(self, request, *, writable, exists, available, services):
        """回执必须与原请求相符。宿主实际创建文件时仍应以不可覆盖方式再次核对。"""
        if not request or request != self._queue.checking:
            return False
        self._timeout.stop()
        try:
            req = self._queue.checked(request, writable=writable, exists=exists, available=available,
                                      services=services, allow_overwrite=self._allow_overwrite)
        except EditConflict as exc:
            self._changed()
            code = "writable" if exc.code == "directory" else exc.code
            self._note(self._detail(code))
            self._focus_problem(code)
            return False
        self._availability()
        self._timeout.start()
        if req.retry_of is not None:
            self.retry_requested.emit(req.retry_of, req)
        else:
            self.export_requested.emit(req)
        return True

    def reject_export(self, operation_id, reason):
        if self._queue.reject(operation_id):
            self._timeout.stop()
            self._changed()
            self._note(reason)
            return True
        return False

    def query_pending(self):
        """超时只查询，不重发排队或编码请求。"""
        if req := self._queue.pending or self._queue.checking:
            self._query.show()
            self.query_requested.emit(req.operation_id)

    def jobs(self):
        return dict(self._queue.jobs)

    def set_jobs(self, jobs):
        """按条应用宿主回执。返回实际接受数，超容量或过期的行不妨碍同批其余任务。"""
        count = 0
        for job in jobs:
            old = self._queue.jobs.get(job.id)
            request = self._queue.pending
            try:
                if not self._queue.put(job):
                    continue
            except EditConflict as exc:
                if exc.code != "capacity":
                    raise
                continue
            count += 1
            job = self._queue.jobs[job.id]
            if request and not self._queue.pending:
                self._timeout.stop()
                self._changed(keep_check=True)
            elif not old and len(self._queue.jobs) == self._queue.capacity:
                self._availability()
            if not old:
                self._jobs.current = job.id
            if not old or job.state != old.state or job.phase != old.phase:
                self._jobs.refresh()
                text = "   ".join((self._jobs.describe(job), self._jobs.state.text() if self._jobs.current == job.id
                                   else tr(self, "media.export"+job.state.title()), job.phase, job.file, job.reason))
                _announce(self, text)
                self.job_changed.emit(job)
            else:
                self._jobs.schedule()
        return count

    def forget_job(self, job_id):
        if not self._queue.forget(job_id):
            return False
        self._jobs.refresh()
        if not self._queue.checking:
            self._changed()
        return True

    def cancel_job(self, job_id):
        if job_id not in self._queue.jobs:
            return False
        if (version := self._queue.cancel(job_id)) is None:
            return False
        self._jobs.refresh()
        self.cancel_requested.emit(job_id, version)
        return True

    def reject_cancel(self, job_id, reason):
        if job_id not in self._queue.cancelling:
            return False
        self._queue.cancelling.discard(job_id)
        self._jobs.refresh()
        self._note(reason)
        return True

    def retry_job(self, job_id):
        job = self._queue.jobs.get(job_id)
        if job and job.state == "failed":
            return self._check(job.spec, job.id)
        return None

    def on_ui_deactivated(self):
        self._paused = True
        self._cancel_preview()
        self._jobs.timer.stop()

    def on_ui_activated(self):
        self._paused = False
        self._schedule_preview()
        self._jobs.refresh()

    def hideEvent(self, event):
        self.on_ui_deactivated()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.on_ui_activated()
