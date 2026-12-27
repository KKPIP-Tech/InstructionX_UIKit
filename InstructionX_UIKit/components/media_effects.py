# -*- coding: utf-8 -*-
"""效果与转场浏览。只维护可见封面、一个试用任务和当前应用请求。"""

from dataclasses import replace
from fractions import Fraction
from math import ceil, floor, isfinite

from PySide6.QtCore import QEvent, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._surface import Surface, ink
from ..media.assets import ThumbnailRequest, Thumbnails
from ..media.edits import EditSession
from ..media.effects import EffectCapabilities, EffectPreview, EffectTarget, effect_mime, plan_effect
from ..media.sequence import EditConflict
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .line_edit import LineEdit
from .media_video import VideoViewer
from .segmented import SegmentedControl
from .slider import Slider
from .spin_box import SpinBox


class _Gallery(Surface):
    def __init__(self, browser, backend):
        super().__init__(browser, backend=backend)
        self.browser = browser
        self.hits = []
        self.offset = self.maximum = 0
        self.down = self.hover = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._hover)
        self.setMinimumSize(148, 208)

    def grid(self):
        gap = T("layout.gutter")
        count = max(1, (self.width()+gap)//(144+gap))
        width = (self.width()-(count-1)*gap)/count
        return count, width, min(156, width*9/16+28), gap

    def _draw(self, p):
        v = self.browser
        items = v._shown
        n, w, h, gap = self.grid()
        step = h+gap
        self.maximum = max(0, ceil(len(items)/n)*step-gap-self.height())
        self.offset = min(self.maximum, max(0, self.offset))
        self.hits = []
        if not items:
            p.text(QRectF(self.rect()), tr(v, "media.empty"), "text.secondary", "center")
        wanted = []
        for i in range(n*floor(self.offset/step), min(len(items), n*ceil((self.offset+self.height())/step))):
            item = items[i]
            x, y = (i % n)*(w+gap), (i//n)*step-self.offset
            rect = QRectF(x+1, y+1, w-2, h-2)
            active = v._selected == item.id
            self.hits.append((rect, item))
            p.box(rect, "primary.subtle" if active else "bg.subtle", T("radius.md"),
                  border="primary" if active else "border.strong" if item.id == self.hover else "border",
                  width=2 if active else 1)
            area = rect.adjusted(4, 4, -4, -28)
            if item.cover and area.bottom() > 0:
                dpr = self.devicePixelRatioF()
                size = (max(1, round(area.width()*dpr)), max(1, round(area.height()*dpr)))
                request = ThumbnailRequest(item.id, item.version, v._position, Fraction(0), size,
                                           v._caps.color_version, item.cover)
                wanted.append(request)
                img = v._images.get(request)
                if img:
                    p.image(area, img)
            if not item.available:
                text = tr(v, "media.effectPreparing", progress=f"{item.progress:.0%}" if item.progress else "")
                p.box(area, ink("bg.base", .72), 4)
                p.text(area, text, "text.secondary", "center")
            text = item.title
            if item.id in v._favorites:
                text = "★  "+text
            p.text(QRectF(x+10, y+h-27, w-36, 24), text, "primary" if active else "text.primary",
                   bold=active)
            if active:
                p.polygon(((x+w-22, y+h-16), (x+w-18, y+h-12), (x+w-10, y+h-21)),
                          border="primary", width=2, closed=False)
        if v.isVisible() and not v._paused:
            v._images.update(wanted)
        if self.maximum:
            height = max(20, self.height()**2/(self.height()+self.maximum))
            p.box(QRectF(self.width()-5, self.offset*(self.height()-height)/self.maximum, 4, height),
                  ink("text.secondary", .68), 2)

    def _at(self, pos):
        return next((p for rect, p in self.hits if rect.contains(pos)), None)

    def _hover(self):
        if self.hover and self.browser.isVisible():
            self.browser.request_preview(self.hover)

    def mouseMoveEvent(self, event):
        item = self._at(event.position())
        key = item.id if item else None
        if self.down and (event.position()-self.down[0]).manhattanLength() >= QApplication.startDragDistance():
            preset = self.down[1]
            self.down = None
            self.timer.stop()
            self.browser.cancel_preview()
            if self.browser.compatible(preset):
                drag = QDrag(self)
                drag.setMimeData(effect_mime(preset, self.browser._duration.value(), self.browser.alignment()))
                drag.exec(Qt.CopyAction)
                drag.deleteLater()
            return
        if self.hover != key:
            self.hover = key
            self.timer.stop()
            self.browser.cancel_preview()
            if key and not self.down:
                self.timer.start(250)
            self.redraw()

    def mousePressEvent(self, event):
        item = self._at(event.position())
        if item and event.button() == Qt.LeftButton:
            self.browser.select_preset(item.id)
            self.down = event.position(), item
            self.timer.stop()

    def mouseReleaseEvent(self, event):
        self.down = None

    def leaveEvent(self, event):
        self.hover = None
        self.timer.stop()
        self.browser.cancel_preview()
        self.redraw()
        super().leaveEvent(event)

    def wheelEvent(self, event):
        self.offset = min(self.maximum, max(0, self.offset-(event.pixelDelta().y() or event.angleDelta().y())))
        self.hover = None
        self.timer.stop()
        self.browser.cancel_preview()
        self.redraw()


class EffectBrowser(QWidget):
    """目录及宿主能力独立输入。试用帧永远不写回项目。"""

    cover_requested = Signal(object)
    cover_cancelled = Signal(object)
    preview_requested = Signal(object)
    preview_cancelled = Signal(object)
    preview_seek_requested = Signal(object, float)
    resource_requested = Signal(object)
    favorite_changed = Signal(str, bool)
    target_changed = Signal(object)
    effect_requested = Signal(object)
    transition_requested = Signal(object)
    instances_created = Signal(object, object)
    edit_rejected = Signal(object, str)
    _kinds = ("video", "transition", "audio")
    _alignments = ("center", "start", "end")

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._session = EditSession(self)
        self._session.requested.connect(self._publish)
        self._session.rejected.connect(self.edit_rejected)
        self._images = Thumbnails(self)
        self._images.requested.connect(self.cover_requested)
        self._images.cancelled.connect(self.cover_cancelled)
        self._images.ready.connect(self._cover_ready)
        self._caps, self._catalog, self._favorites = EffectCapabilities(), {}, set()
        self._targets, self._shown = (), ()
        self._static_key = None
        self._kind, self._position = "video", 0
        self._target = self._sequence = self._selected = self._preview = self._limit = None
        self._paused, self._parameters = False, {}
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(T("layout.gutter"))
        header = ToolRow(self)
        self._title = QLabel(self)
        set_font(self._title, "title.sm", "semibold")
        bind_text(self._title, "media.effectBrowser")
        header.addWidget(self._title)
        self._destination = ComboBox(parent=self)
        bind_text(self._destination, "media.effectTarget", "accessibleName")
        header.addWidget(self._destination, 1)
        self._tabs = SegmentedControl(parent=self)
        bind_text(self._tabs, "media.effectBrowser", "accessibleName")
        header.addWidget(self._tabs)
        self._compact_tabs = ComboBox(parent=self)
        self._compact_tabs.activated.connect(self._change_kind)
        bind_text(self._compact_tabs, "media.effectBrowser", "accessibleName")
        header.addWidget(self._compact_tabs)
        self._layout.addWidget(header)
        self._compact_choices = ComboBox(parent=self)
        self._compact_choices.activated.connect(self._choose)
        bind_text(self._compact_choices, "media.effectList", "accessibleName")
        self._layout.addWidget(self._compact_choices)
        self._details = Button(parent=self)
        self._details.setCheckable(True)
        self._details.toggled.connect(self._responsive)
        self._layout.addWidget(self._details)
        self._body = QHBoxLayout()
        self._body.setSpacing(T("layout.gutter"))
        self._layout.addLayout(self._body, 1)
        self._list = QWidget(self)
        self._body.addWidget(self._list)
        left = QVBoxLayout(self._list)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(T("layout.inline.gap"))
        self._query = LineEdit(parent=self._list)
        bind_text(self._query, "media.effectSearch", "placeholderText")
        self._groups, self._choice = ComboBox(parent=self._list), ComboBox(parent=self._list)
        self._favonly = CheckBox(parent=self._list)
        bind_text(self._favonly, "media.effectFavOnly")
        for w, k in ((self._query, "effectSearch"), (self._groups, "category"), (self._choice, "effectList")):
            bind_text(w, "media."+k, "accessibleName")
            left.addWidget(w)
        left.addWidget(self._favonly)
        self._favorite = CheckBox(parent=self._list)
        bind_text(self._favorite, "media.effectFav")
        left.addWidget(self._favorite)
        left.addStretch()
        self._gallery = _Gallery(self, "auto" if backend == "rhi" else backend)
        bind_text(self._gallery, "media.effectList", "accessibleName")
        self._body.addWidget(self._gallery, 1)
        self._detail = QWidget(self)
        self._body.addWidget(self._detail)
        right = QVBoxLayout(self._detail)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(T("layout.inline.gap"))
        self._name = QLabel(self)
        self._name.setTextFormat(Qt.PlainText)
        set_font(self._name, "md", "semibold")
        right.addWidget(self._name)
        self._viewer = VideoViewer(self._detail, controls=False, backend="auto" if backend == "canvas" else backend)
        self._viewer.setMinimumHeight(104)
        right.addWidget(self._viewer, 1)
        self._progress = Slider(maximum=1000, parent=self._detail)
        bind_text(self._progress, "media.effectProgress", "accessibleName")
        right.addWidget(self._progress)
        self._duration = SpinBox(1, 2147483647, 1, parent=self._detail)
        self._align = ComboBox(parent=self._detail)
        self._insert = ComboBox(parent=self._detail)
        for field, key in ((self._duration, "effectDuration"), (self._align, "effectAlign"),
                           (self._insert, "effectInsert")):
            bind_text(field, "media."+key, "accessibleName")
            bind_text(field, "media."+key, "toolTip")
        self._duration.setKeyboardTracking(False)
        controls = ToolRow(self._detail)
        controls.addWidget(self._duration)
        controls.addWidget(self._align, 1)
        right.addWidget(controls)
        right.addWidget(self._insert)
        trial = ToolRow(self._detail)
        self._try, self._cancel, self._retry, self._shorten = (Button(parent=self._detail) for _ in range(4))
        self._apply = Button(parent=self._detail, variant="primary")
        for w, k in ((self._try, "effectPreview"), (self._cancel, "cancel"), (self._retry, "effectRecheck")):
            bind_text(w, "media."+k)
            trial.addWidget(w)
        right.addWidget(trial)
        right.addWidget(self._shorten)
        right.addWidget(self._apply)
        self._status = QLabel(self)
        self._status.setTextFormat(Qt.PlainText)
        self._status.setWordWrap(True)
        set_font(self._status, "sm")
        self._layout.addWidget(self._status)
        self._tabs.currentChanged.connect(self._change_kind)
        self._groups.activated.connect(self._filter)
        self._query.textChanged.connect(self._filter)
        self._choice.activated.connect(self._choose)
        self._favonly.toggled.connect(self._filter)
        self._favorite.clicked.connect(self._star)
        self._destination.activated.connect(self._choose_target)
        self._try.clicked.connect(self._trial)
        self._cancel.clicked.connect(self.cancel_preview)
        self._retry.clicked.connect(self._retry_resource)
        self._apply.clicked.connect(self.apply_selected)
        self._shorten.clicked.connect(self._shorten_duration)
        self._align.activated.connect(self._timing)
        self._duration.valueChanged.connect(self._timing)
        self._insert.activated.connect(self._timing)
        self._progress.valueChanged.connect(self._seek)
        self._responsive()
        watch(self)
        self._retranslate()

    def _responsive(self):
        narrow = self.width() < 674
        showing = narrow and self._details.isChecked()
        self._details.setVisible(narrow)
        self._details.setText(tr(self, "media.effectList" if showing else "media.effectDetails"))
        self._list.setVisible(not showing and self.width() >= 442)
        self._gallery.setVisible(not showing)
        self._detail.setVisible(not narrow or showing)
        self._tabs.setVisible(self.width() >= 420)
        self._compact_tabs.setVisible(self.width() < 420)
        self._compact_choices.setVisible(self.width() < 442 and not showing)
        self._compact_choices.setCurrentIndex(self._choice.currentIndex())
        self._compact_tabs.setCurrentIndex(self._kinds.index(self._kind))
        self._title.setVisible(not narrow)
        self._list.setMaximumWidth(158)
        self._detail.setMaximumWidth(16777215 if narrow else min(320, max(240, self.width()//3)))
        self._detail.setMinimumWidth(0 if narrow else 224)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._responsive()

    def _retranslate(self):
        labels = [tr(self, "media.effect"+k.title()) for k in self._kinds]
        self._tabs.set_items(labels, emit=False)
        self._compact_tabs.set_items(labels)
        self._tabs.set_current(self._kinds.index(self._kind), animate=False, emit=False)
        index = self._align.currentIndex()
        self._align.set_items([tr(self, "media.effect"+a.title()) for a in self._alignments])
        self._align.setCurrentIndex(max(0, index))
        self._categories()
        self._targets_list()

    def set_catalog(self, presets, *, favorites=()):
        items = tuple(presets)
        catalog = {p.id: p for p in items}
        if len(catalog) != len(items):
            raise EditConflict("duplicate")
        self.cancel_preview()
        self._catalog, self._favorites = catalog, set(favorites)
        self._parameters.clear()
        self._images.clear(reset=True)
        self._categories()

    def set_capabilities(self, capabilities):
        if not isinstance(capabilities, EffectCapabilities):
            raise TypeError("需要 EffectCapabilities")
        self.cancel_preview()
        self._caps = capabilities
        self._refresh()

    def set_kind(self, kind):
        self._tabs.set_current(self._kinds.index(kind), animate=False, emit=False)
        self._kind = kind
        self._categories()

    def _change_kind(self, index):
        self.set_kind(self._kinds[index])

    def _categories(self):
        self._groups.clear()
        rows = [p for p in self._catalog.values() if p.kind == self._kind]
        self._groups.addItem(f"{tr(self, 'media.all')}   {len(rows)}", "")
        for category in dict.fromkeys(p.category for p in rows if p.category):
            self._groups.addItem(f"{category}   {sum(1 for p in rows if p.category == category)}", category)
        self._filter()

    def _filter(self):
        self.cancel_preview()
        query = self._query.text().casefold()
        group = self._groups.currentData()
        self._shown = tuple(p for p in self._catalog.values() if p.kind == self._kind
                            and (not group or p.category == group) and (not self._favonly.isChecked() or
                            p.id in self._favorites) and query in (p.title+" "+p.category).casefold())
        self._choice.clear()
        self._compact_choices.set_items([p.title for p in self._shown])
        for preset in self._shown:
            self._choice.addItem(preset.title, preset.id)
        if self._selected not in {p.id for p in self._shown}:
            self._selected = self._shown[0].id if self._shown else None
            self._parameters = {}
        self._gallery.offset = 0
        self._refresh()

    def _choose(self, index):
        self.select_preset(self._choice.itemData(index))

    def select_preset(self, key):
        if self._choice.findData(key) < 0:
            return False
        self.cancel_preview()
        if key != self._selected:
            self._parameters = {}
        self._selected = key
        n, _, height, gap = self._gallery.grid()
        y = self._choice.findData(key)//n*(height+gap)
        if not self._gallery.offset <= y <= self._gallery.offset+self._gallery.height()-height:
            self._gallery.offset = y
        self._refresh()
        return True

    def _star(self, enabled):
        if self._selected:
            if enabled:
                self._favorites.add(self._selected)
            else:
                self._favorites.discard(self._selected)
            self.favorite_changed.emit(self._selected, enabled)
            self._filter()

    def set_parameters(self, values):
        self.cancel_preview()
        self._parameters = dict(values)
        self._refresh()

    def put_cover(self, request, image):
        return self._images.put(request, image)

    def _cover_ready(self):
        self._gallery.redraw()
        self._static()

    def set_target(self, sequence, target=None, *, choices=(), operation_id=None, reset=False, frame=0):
        """由主机提供合法的片段或接缝。set_target 不发出主动选择事件。"""
        targets = tuple(choices)
        if target and target not in targets:
            targets = (target, *targets)
        if any(not isinstance(t, EffectTarget) or t.revision != sequence.revision for t in targets):
            raise EditConflict("stale")
        if not self._session.sync(sequence.revision, operation_id=operation_id, reset=reset):
            return False
        self._sequence, self._position = sequence, frame
        self._targets, self._target = targets, target
        self._targets_list()
        return True

    def _targets_list(self):
        self._destination.clear()
        self._destination.addItem(tr(self, "media.effectTarget"))
        for t in self._targets:
            self._destination.addItem(t.label or " / ".join(t.clips))
        self._destination.setCurrentIndex(1+self._targets.index(self._target) if self._target else 0)
        self._sync_target()

    def _choose_target(self, i):
        self._target = self._targets[i-1] if i else None
        self._sync_target()
        self.target_changed.emit(self._target)

    def _sync_target(self):
        self.cancel_preview()
        self._insert.clear()
        self._insert.addItem(tr(self, "media.effectStack"), None)
        if self._target:
            t = self._target
            if t.existing and t.existing.duration:
                self.set_timing(t.existing.duration, t.existing.align)
            if self._sequence and set(t.clips) <= self._sequence.clip_map.keys():
                count = min(len(self._sequence.clip_map[k].effects) for k in t.clips)
                for i in range(count+1):
                    self._insert.addItem(str(i+1), i)
                if t.index is not None:
                    self._insert.setCurrentIndex(self._insert.findData(t.index))
        self._refresh()

    def select_drop(self, preset, target):
        if not self.compatible(preset, target):
            self._status.setText(tr(self, "media.effectOutdated"))
            return False
        self._query.clear()
        self._favonly.setChecked(False)
        self.set_kind(preset.kind)
        self.select_preset(preset.id)
        self.set_target(self._sequence, target, choices=self._targets, frame=self._position)
        self.target_changed.emit(target)
        return True

    def set_timing(self, duration, align="center"):
        if type(duration) is not int or not 1 <= duration <= self._duration.maximum() or align not in self._alignments:
            raise ValueError("转场对齐或时长无效")
        with QSignalBlocker(self._duration):
            self._duration.setValue(duration)
        self._align.setCurrentIndex(self._alignments.index(align))
        self._timing()

    def _timing(self):
        self.cancel_preview()
        self._refresh()

    def alignment(self):
        return self._alignments[self._align.currentIndex()]

    def selected_preset(self):
        return self._catalog.get(self._selected)

    def compatible(self, preset, target=None):
        if not preset or self._catalog.get(preset.id) != preset:
            return False
        try:
            self._caps.check(preset)
            if target:
                target.validate(self._sequence, preset)
            return True
        except EditConflict:
            return False

    def _plan(self, preset):
        target = self._target
        if target and target.cut is None:
            target = replace(target, index=self._insert.currentData())
        return plan_effect(self._sequence, target, preset, self._caps, duration=self._duration.value(),
                           align=self.alignment(), parameters=self._parameters if preset.id == self._selected else {})

    def _static(self):
        if self._preview:
            return
        cached = next((self._images.get(c) for c in self._images.wanted.values()
                       if c.source_id == self._selected and self._images.get(c)), None)
        if cached is not None:
            if self._static_key != cached.cacheKey():
                self._viewer.set_frame(cached, source_id=self._selected)
                self._static_key = cached.cacheKey()
        elif self._static_key is not None:
            self._static_key = None
            self._viewer.clear()

    def _refresh(self):
        p, target = self.selected_preset(), self._target
        self._limit = None
        self._choice.setCurrentIndex(self._choice.findData(self._selected))
        self._responsive()
        self._favorite.setEnabled(bool(p))
        self._favorite.setChecked(self._selected in self._favorites)
        self._name.setText(p.title if p else tr(self, "media.empty"))
        transition = self._kind == "transition"
        self._insert.setVisible(not transition)
        self._align.setVisible(transition)
        self._duration.setVisible(transition)
        self._apply.setText(tr(self, "media.transitionApply" if transition else "media.effectApply"))
        self._gallery.redraw()
        self._static()
        self._retry.setVisible(bool(p and not self.compatible(p)))
        self._cancel.setEnabled(bool(self._preview))
        self._progress.setEnabled(bool(self._preview))
        status, enabled = [], False
        if self._session.pending:
            status.append(tr(self, "media.pending"))
        elif not p:
            status.append(tr(self, "media.empty"))
        elif not p.available:
            status.append(tr(self, "media.effectPreparing", progress=f"{p.progress:.0%}" if p.progress else ""))
        elif not self.compatible(p):
            status.append(tr(self, "media.effectUnavailable"))
            if target and target.existing:
                status.append(target.existing.preset_id)
                if target.existing.bypass:
                    status.append(tr(self, "media.effectBypass"))
        elif not target or transition != (target.cut is not None):
            status.append(tr(self, "media.effectCut" if transition else "media.effectNone"))
        else:
            try:
                target.validate(self._sequence, p)
                if transition:
                    tail, head = target.available(self._sequence)
                    limit = target.max_duration(self._sequence, self.alignment())
                    status.append(tr(self, "media.effectHandles", left=tail, right=head, limit=limit))
                edit = self._plan(p)
                if edit.after.span:
                    a, b = edit.after.span
                    status.append(tr(self, "media.effectRange", start=a, end=b,
                                     seconds=f"{float((b-a)/self._sequence.frame_rate):.3g}"))
                if target.existing:
                    status.append(tr(self, "media.effectExisting", old=target.existing.preset_id,
                                     fields=", ".join(edit.after.dropped) or "—"))
                    if target.existing.bypass:
                        status.append(tr(self, "media.effectBypass"))
                enabled = True
            except EditConflict as exc:
                if exc.code == "handles":
                    self._limit = exc.target
                    if self._limit == 0:
                        status.append(tr(self, "media.effectCut"))
                elif exc.code == "incompatible":
                    status.append(tr(self, "media.effectMismatch", ids=", ".join(exc.target)))
                else:
                    status.append(tr(self, "media.invalid" if exc.code == "parameter" else "media.effectOutdated"))
        self._shorten.setVisible(bool(self._limit))
        if self._limit:
            self._shorten.setText(tr(self, "media.effectShorten", frames=self._limit))
        self._apply.setEnabled(enabled)
        self._try.setEnabled(enabled and bool(self._caps.quality))
        self._status.setText("    ".join(status))
        self._status.setToolTip(self._status.text())

    def _shorten_duration(self):
        if self._limit:
            self._duration.setValue(self._limit)

    def _retry_resource(self):
        if self.selected_preset():
            self._images.retry()
            self.resource_requested.emit(self.selected_preset())

    def _trial(self):
        self.request_preview()

    def request_preview(self, key=None):
        p = self._catalog.get(key or self._selected)
        if not p or self._session.pending or not self._caps.quality or self._paused:
            return None
        try:
            plan = self._plan(p).after
        except EditConflict:
            return None
        self.cancel_preview()
        req = self._preview = EffectPreview(plan, self._caps.quality, self._caps.color_version, self._position)
        self._name.setText(p.title)
        self._cancel.setEnabled(True)
        self._progress.setEnabled(True)
        self.preview_requested.emit(req)
        return req

    def _seek(self, value):
        if self._preview:
            self.preview_seek_requested.emit(self._preview, value/1000)

    def set_preview(self, request, frame, progress=0):
        if (self._preview is None or self._preview != request or self._paused
                or not isfinite(progress) or not 0 <= progress <= 1):
            return False
        if not self._viewer.set_frame(frame):
            return False
        self._static_key = None
        with QSignalBlocker(self._progress):
            self._progress.setValue(round(progress*1000))
        self._name.setText(f"{request.plan.preset.title}    {progress:.0%}")
        return True

    def cancel_preview(self):
        self._gallery.timer.stop()
        if not self._preview:
            return False
        req, self._preview = self._preview, None
        self._viewer.clear()
        self._static_key = None
        with QSignalBlocker(self._progress):
            self._progress.setValue(0)
        self._refresh()
        self.preview_cancelled.emit(req)
        return True

    def apply_selected(self):
        preset = self.selected_preset()
        if not preset or self._session.pending:
            return False
        try:
            edit = self._plan(preset)
        except EditConflict:
            self._refresh()
            return False
        self.cancel_preview()
        return self._session.submit(edit)

    def _publish(self, edit):
        self._refresh()
        if edit.kind == "transition":
            self.transition_requested.emit(edit)
        else:
            self.effect_requested.emit(edit)

    def confirm_effect(self, operation_id, sequence, target, *, instance_ids, choices=()):
        """确认宿主创建的独立实例。转场只返回一个 ID，片段特效按目标顺序回执。"""
        pending = self._session.pending
        if not pending or pending.operation_id != operation_id:
            return False
        ids = tuple(instance_ids)
        expected = 1 if pending.kind == "transition" else len(pending.targets)
        if (len(ids) != expected or len(set(ids)) != expected or not all(ids)
                or not target or target.clips != pending.targets or target.cut != pending.after.target.cut):
            return False
        if not self.set_target(sequence, target, choices=choices, operation_id=operation_id, frame=self._position):
            return False
        self._status.setText(tr(self, "media.effectApplied", ids=", ".join(map(str, ids))))
        self.instances_created.emit(pending, ids)
        return True

    def reject_edit(self, operation_id, reason):
        if self._session.reject(operation_id, reason):
            self._refresh()
            self._status.setText(str(reason))
            return True
        return False

    def viewport(self):
        return self._gallery

    def on_ui_deactivated(self):
        self._paused = True
        self.cancel_preview()
        self._images.clear()

    def on_ui_activated(self):
        self._paused = False
        self._gallery.redraw()

    def hideEvent(self, event):
        self.on_ui_deactivated()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.on_ui_activated()

    def changeEvent(self, event):
        if event.type() == QEvent.ActivationChange and not self.isActiveWindow() and hasattr(self, "_gallery"):
            self.cancel_preview()
        super().changeEvent(event)
