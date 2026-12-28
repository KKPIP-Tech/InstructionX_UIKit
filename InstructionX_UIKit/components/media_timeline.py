# -*- coding: utf-8 -*-
"""媒体时间轴。每条轨道使用同一个有理时间窗和已呈现的播放头。"""

from dataclasses import replace
from fractions import Fraction
from math import ceil, floor, isfinite

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media.assets import MediaDrop, read_range
from ..media._lanes import Lanes
from ..media._rows import ToolRow
from ..media._ruler import Ruler
from ..media.edits import identity
from ..media.effects import EffectTarget, read_effect
from ..media.sequence import EditConflict, MediaSequence
from ._media_review import Review
from ._media_strips import TrackContent
from ._media_tracks import TrackTools
from ..media.timing import CommandQueue, FrameClock, MediaWindow, rational
from ..theme import T, set_font, set_property
from .button import Button
from .line_edit import LineEdit
from .segmented import SegmentedControl


class MediaTimeline(QWidget):
    """独立标尺、项目时间窗与播放定位。位置以帧号表示，窗口与时间戳以秒表示。"""

    window_changed = Signal(object, object, str, int)
    scrubbed = Signal(object)
    seek_requested = Signal(object)
    loop_requested = Signal(object)
    live_requested = Signal()
    edit_previewed = Signal(object)
    edit_requested = Signal(object)
    edit_rejected = Signal(object, str)
    edit_cancelled = Signal(object)
    selection_changed = Signal(object)
    policy_changed = Signal(object)
    marker_edit_requested = Signal(object)
    marker_activated = Signal(str, str)
    jump_requested = Signal(str, object, int)
    insert_requested = Signal(object)
    effect_dropped = Signal(object, object)
    thumbnail_requested = Signal(object)
    request_cancelled = Signal(object)
    _units = ("tc", "frames", "samples")

    def __init__(self, parent=None, *, backend="auto", overview=True, controls=True):
        super().__init__(parent)
        self._clock = FrameClock(1)
        self._valid = False
        self._sample_rate = None
        self._window_revision = 0
        self._unit = "tc"
        self._window = MediaWindow(0, 1)
        self._bounds = self._loop = None
        self._pts = Fraction(0)
        self._overview = ()
        self._queue = CommandQueue()
        self._error = ""
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(T("layout.inline.gap"))
        top = self._header = ToolRow(self)
        self._layout.addWidget(top)
        self._title = QLabel(self._header)
        set_font(self._title, "title.sm", "semibold")
        self._rate = QLabel(self._header)
        set_font(self._rate, "sm")
        set_property(self._rate, "role", "secondary")
        self._units_view = SegmentedControl(parent=self._header)
        self._units_view.currentChanged.connect(self._change_unit)
        bind_text(self._units_view, "media.timeUnit", "accessibleName")
        top.addWidget(self._title)
        top.addWidget(self._rate)
        top.addStretch(1)
        top.addWidget(self._units_view)
        self._review = None
        self._content = None
        self._accept_drop = self._effect_filter = None
        self.setAcceptDrops(True)
        self._tools = None
        self._controls = controls
        self._view = Ruler(self, backend)
        self._view.overview = bool(overview)
        self._view.setMinimumHeight(212 if overview else 112)
        bind_text(self._view, "media.ruler", "accessibleName")
        self._layout.addWidget(self._view, 1)
        row = self._footer = ToolRow(self)
        self._layout.addWidget(row)
        self._fields, self._prompts = [], []
        for key, caption in (("startAt", "windowStart"), ("visibleFrames", "windowLength"),
                             ("headFrame", "headShort")):
            prompt = QLabel(self._footer)
            set_font(prompt, "sm")
            bind_text(prompt, "media."+caption)
            row.addWidget(prompt)
            self._prompts.append(prompt)
            field = LineEdit(parent=self._footer)
            bind_text(field, "media."+key, "accessibleName")
            bind_text(field, "media."+key, "toolTip")
            field.setMinimumWidth(T("layout.control.h.md")*2)
            field.setMaximumWidth(T("layout.control.h.md")*5)
            field.returnPressed.connect(self._enter)
            row.addWidget(field, 1)
            self._fields.append(field)
        self._locate = Button(parent=self._footer)
        self._locate.clicked.connect(self.locate_head)
        self._clear = Button(parent=self._footer)
        self._clear.clicked.connect(self._clear_loop)
        bind_text(self._clear, "media.clearLoop")
        row.addWidget(self._locate)
        row.addWidget(self._clear)
        self._status = QLabel(self)
        self._status.setWordWrap(True)
        self._status.setTextFormat(Qt.PlainText)
        set_font(self._status, "sm")
        self._layout.addWidget(self._status)
        self._header.setVisible(controls)
        self._footer.setVisible(controls)
        self._status.setVisible(controls)
        watch(self)
        self._retranslate()

    def _retranslate(self):
        self._view.invalidate_layer()
        if self._tools:
            self._tools.retranslate()
        if self._review:
            self._review.retranslate()
        self._title.setText(tr(self, "media.timeline" if self._view.lanes else "media.ruler"))
        self._units_view.set_items([tr(self, "media."+n) for n in self._units], emit=False)
        self._units_view.set_current(self._units.index(self._unit), animate=False, emit=False)
        self._refresh()

    def set_timebase(self, frame_rate, *, sample_rate=None, offset=0, epoch=None, playback_id=None, drop_frame=False):
        """设置正有理帧率、可选采样率与时码帧偏移。时基变更撤销未确认的旧手势。"""
        if epoch is not None and epoch < self._queue.epoch:
            return False
        try:
            clock = FrameClock(frame_rate, offset=offset, drop_frame=drop_frame)
            sample_rate = None if sample_rate is None else rational(sample_rate)
            if sample_rate is not None and sample_rate <= 0:
                raise ValueError
        except (ValueError, TypeError, ZeroDivisionError, OverflowError):
            self._valid = False
            self._queue.pending.clear()
            self._refresh()
            return False
        self._queue.reset(self._queue.epoch+1 if epoch is None else epoch, playback_id)
        self._view.cancel()
        self._clock, self._sample_rate = clock, sample_rate
        self._valid = True
        self._loop = None
        if self._unit == "samples" and not sample_rate:
            self.display_unit("tc")
        self._refresh()
        return True

    def set_bounds(self, start=None, end=None):
        """传入可回看范围，未知时长且不可回看时无参数调用。"""
        bounds = None if start is None and end is None else MediaWindow(start, end)
        if bounds and bounds.duration*self._clock.rate < 1:
            raise ValueError("范围至少需要一帧")
        self._view.cancel()
        self._bounds = bounds
        # 直播窗口可滚动。仍在窗口内的请求可以完成，窗口外的旧回执不能再改播放头。
        pending = self._queue.pending
        seek = pending.get("position")
        if seek and (not bounds or self._clamp(seek.value) != seek.value):
            pending.pop("position")
        loop = pending.get("loop")
        if loop and (not bounds or not self._valid_loop(loop.value)):
            pending.pop("loop")
        self._window = self._window.bounded(bounds)
        if self._loop and (not bounds or self._loop[0] < self._start_frame()
                           or self._loop[1] > self._end_frame()):
            self._loop = None
        self._refresh()

    def set_overview(self, peaks):
        """传入已归一化的等时长幅度桶，无值时只绘制窗口边界。"""
        values = tuple(map(float, peaks))
        if any(not isfinite(v) or not 0 <= v <= 1 for v in values):
            raise ValueError("概览幅值须位于 0 至 1")
        self._overview = values
        self._view.invalidate_layer()

    def set_window(self, start, end, *, revision=None):
        """外部同步视野，不再次发出 window_changed。"""
        if revision is not None and revision <= self._window_revision:
            return False
        w = MediaWindow(start, end)
        if self._valid and w.duration*self._clock.rate < 1:
            raise ValueError("时间窗至少需要一帧")
        self._window = w.bounded(self._bounds)
        if revision is not None:
            self._window_revision = revision
        self._refresh()
        return True

    def time_window(self):
        return self._window

    def _window_to(self, w, source, anchor):
        w = w.bounded(self._bounds)
        if w != self._window:
            self._window = w
            self._window_revision += 1
            self._refresh()
            self.window_changed.emit(w, anchor, source, self._window_revision)

    def _center(self, t):
        self._window_to(self._window.moved(t-self._window.start-self._window.duration/2), "center", t)

    def zoom(self, factor, offset, width):
        """围绕逻辑像素 offset 对应的项目时刻缩放。"""
        if not self._valid:
            return
        w = self._window
        factor = min(rational(factor), w.duration*self._clock.rate)
        self._window_to(w.zoom(factor, offset, width), "zoom", w.at(offset, width))

    def locate_head(self):
        if self._bounds:
            self._center(self._pts)
        else:
            self.live_requested.emit()

    def display_unit(self, unit=None):
        if unit is None:
            return self._unit
        if unit not in self._units or (unit == "samples" and not self._sample_rate):
            return False
        self._unit = unit
        self._units_view.set_current(self._units.index(unit), emit=False, animate=False)
        self._refresh()
        return True

    def _change_unit(self, index):
        self.display_unit(self._units[index])

    def _format(self, seconds):
        if self._unit == "samples":
            return str(floor(seconds*self._sample_rate))
        frame = self._clock.frame_at(seconds)
        return self._clock.timecode(frame) if self._unit == "tc" else str(frame)

    def _start_frame(self):
        return floor(self._bounds.start*self._clock.rate)

    def _end_frame(self):
        return ceil(self._bounds.end*self._clock.rate)

    def _clamp(self, frame, *, endpoint=False):
        if not self._bounds:
            return frame
        return max(self._start_frame(), min(self._end_frame()-int(not endpoint), frame))

    def request_seek(self, frame):
        """提交精确定位，先保留已确认位置，等待实际解码结果。"""
        if not (self._bounds and self._valid and type(frame) is int):
            return None
        command = self._queue.request("seek", self._clamp(frame), domain="position")
        self._refresh()
        self.seek_requested.emit(command)
        return command

    def set_position(self, frame, *, epoch=None, request=None, pts=None, playback_id=None):
        if playback_id is not None and playback_id != self._queue.playback_id:
            return False
        if epoch is not None and epoch != self._queue.epoch:
            return False
        if type(frame) is not int:
            raise TypeError("帧号须为整数")
        actual = self._clock.at(frame) if pts is None else rational(pts)
        if request and (request.domain != "position" or not self._queue.accept(request)):
            return False
        self._pts = actual
        self._error = ""
        self._refresh()
        return True

    def playback_id(self):
        """返回当前播放域。多个组件可由宿主绑定到同一时钟。"""
        return self._queue.playback_id

    def sender_id(self):
        """返回当前组件的命令来源标识，跨素材和世代保持不变。"""
        return self._queue.sender_id

    def position(self):
        return self._clock.frame_at(self._pts)

    def presented_pts(self):
        return self._pts

    def loop_span(self):
        return self._loop

    def _valid_loop(self, span):
        return span is None or (self._bounds and len(span) == 2
                                and all(type(n) is int for n in span)
                                and self._start_frame() <= span[0] < span[1] <= self._end_frame())

    def request_loop(self, span):
        if not self._valid or not self._valid_loop(span):
            self._error = tr(self, "media.oneFrame")
            self._refresh()
            return None
        self._error = ""
        command = self._queue.request("loop", tuple(span) if span else None)
        self._refresh()
        self.loop_requested.emit(command)
        return command

    def _clear_loop(self):
        self.request_loop(None)

    def set_loop(self, span, *, request=None):
        if not self._valid_loop(span):
            return False
        if request and (request.domain != "loop" or not self._queue.accept(request)):
            return False
        self._loop = tuple(span) if span else None
        self._error = ""
        self._refresh()
        return True

    def reject(self, command, reason):
        if not self._queue.accept(command):
            return False
        self._error = str(reason)
        self._view.cancel()
        return True

    def viewport(self):
        return self._view

    def cancel_gesture(self):
        self._view.cancel()

    def _enter(self):
        i = self._fields.index(self.sender())
        try:
            frame = int(self.sender().text())
        except ValueError:
            self._error = tr(self, "media.invalid")
            self._refresh()
            return
        if i == 2:
            self.request_seek(frame)
        else:
            w = self._window
            t = self._clock.at(frame)
            if i == 0:
                self._window_to(w.moved(t-w.start), "input", t)
            elif frame > 0:
                self._window_to(MediaWindow(w.start, w.start+t), "input", w.start)
        self.sender().clearFocus()
        self._refresh()

    def _refresh(self):
        clock, w = self._clock, self._window
        enabled = self._valid and self._bounds is not None
        self._view.setEnabled(self._valid)
        if not self._controls:
            self._view.redraw()
            return
        self._units_view.setEnabled(self._valid)
        self._units_view.set_item_enabled(2, self._sample_rate is not None)
        self._clear.setEnabled(enabled and self._loop is not None)
        self._locate.setText(tr(self, "media.head" if self._bounds else "media.goLive"))
        rate_key = "media.fpsDrop" if clock.drop_frame else "media.fps"
        self._rate.setText(tr(self, rate_key, rate=str(clock.rate)) if self._valid else "")
        length = ceil(w.end*clock.rate)-floor(w.start*clock.rate)
        for field, value in zip(self._fields, (clock.frame_at(w.start), length, self.position())):
            field.setEnabled(enabled)
            if not field.hasFocus():
                field.setText(str(value))
        parts = [tr(self, "media.confirmTime", time=self._format(self._pts)),
                 tr(self, "media.visibleCount", count=length)]
        span = self._view.preview if self._view.preview is not None else self._loop
        if span:
            parts.append(tr(self, "media.loopBounds", start=self._format(clock.at(span[0])),
                            end=self._format(clock.at(span[1])), count=span[1]-span[0]))
        if self._view.skim is not None:
            parts.append(tr(self, "media.pointerTime", time=self._format(clock.at(self._view.skim))))
        if self._queue.pending:
            parts.append(tr(self, "media.clockWait"))
        if not self._valid:
            parts = [tr(self, "media.clockError")]
        self._status.setText(self._error or "  ·  ".join(parts))
        self._view.redraw()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        wide = self.width() >= T("layout.control.h.md")*22
        self._rate.setVisible(wide)
        self._title.setVisible(self.width() >= T("layout.control.h.md")*14)
        for label in self._prompts:
            label.setVisible(wide)

    def _ensure_tools(self):
        if self._tools is None:
            self._tools = TrackTools(self)
            self._layout.insertWidget(1, self._tools)
            self._tools.hide()
        return self._tools

    def set_sequence(self, sequence, *, operation_id=None, reset=False, readonly=False):
        """回填完整序列。只在更换项目时 reset，让跨项目回执失效。"""
        if not isinstance(sequence, MediaSequence):
            raise TypeError("须传入 MediaSequence")
        tools = self._ensure_tools()
        old = tools.sequence
        if old is not None and not reset and old.revision == sequence.revision and old != sequence:
            return False
        if not tools.load(sequence, operation_id, reset, readonly):
            return False
        if self._view.lanes is None:
            self._view.lanes = Lanes(self._view, tools)
            self._view.lanes.content = self._content
            self._view.setMinimumHeight(self._view.top()+T("layout.control.h.md")*6)
        self._view.lanes.effect_drop = None
        if reset or not old or old.frame_rate != sequence.frame_rate:
            self.set_timebase(sequence.frame_rate, sample_rate=self._sample_rate, offset=self._clock.offset,
                              drop_frame=self._clock.drop_frame and sequence.frame_rate == self._clock.rate)
        start = sequence.start/sequence.frame_rate
        end = max(sequence.start+1, sequence.visible_end)/sequence.frame_rate
        self.set_bounds(start, end)
        if reset or old is None:
            self.set_window(start, end)
            self._view.lanes.offset = 0
            self._view.lanes.reveal = None
            self.set_position(sequence.start)
        if self._review and reset:
            self._review.cluster = self._review.current = None
        tools.setVisible(self._controls)
        self._retranslate()
        return True

    def sequence(self):
        return self._tools.sequence if self._tools else None

    def edit_policy(self):
        return self._ensure_tools().policy

    def _policy(self, **fields):
        tools = self._ensure_tools()
        self.cancel_gesture()
        tools.policy = replace(tools.policy, **fields)
        tools.sync_policy()
        self.policy_changed.emit(tools.policy)

    def set_magnetic_enabled(self, enabled):
        self._policy(magnetic=bool(enabled))

    def set_follow_connections(self, enabled):
        self._policy(follow=bool(enabled))

    def set_snap_policy(self, enabled, *, pixels=6, targets=("edge", "marker", "start")):
        if pixels < 0 or not isfinite(pixels):
            raise ValueError("吸附距离无效")
        self._ensure_tools().tolerance = rational(pixels)
        self._policy(snap=bool(enabled), snap_targets=tuple(targets))

    def set_conflict_policy(self, *, anchor="reject", remove="keep"):
        self._policy(anchor=anchor, remove=remove)

    def set_connections_visible(self, visible):
        tools = self._ensure_tools()
        tools.links = bool(visible)
        tools.sync_policy()
        self._view.redraw()

    def set_track_collapsed(self, key, collapsed):
        tools = self._ensure_tools()
        if not self.sequence() or key not in self.sequence().track_map:
            return False
        (tools.collapsed.add if collapsed else tools.collapsed.discard)(key)
        self._view.redraw()
        return True

    def select_clip(self, key):
        return self._tools.select(key) if self.sequence() else False

    def reveal_clip(self, key, *, horizontal=True):
        """下次绘制时滚动至片段所在行。保留选区和播放头，不覆盖用户隐藏或折叠的行。"""
        seq = self.sequence()
        clip = seq.clip_map.get(key) if seq else None
        if not clip or seq.track_map[clip.track_id].hidden:
            return False
        _, row = self._tools.index.row_for[key]
        if row and clip.track_id in self._tools.collapsed:
            return False
        if horizontal:
            a, b = clip.start/seq.frame_rate, clip.end/seq.frame_rate
            if b <= self._window.start or a >= self._window.end:
                self._center((a+b)/2)
        self._view.lanes.reveal = key
        self._view.invalidate_layer()
        return True

    def selected_clip(self):
        return self._tools.selected if self._tools else None

    def request_edit(self, action, target=None, **kwargs):
        """按当前策略发送受控事务。宿主用 set_sequence 或 reject_edit 回填。"""
        if not self.sequence():
            return None
        return self._tools.invoke(action, target, **kwargs)

    def reject_edit(self, operation_id, reason):
        if not self._tools or not self._tools.session.reject(operation_id, reason):
            return False
        self._tools.describe()
        self._tools._info.setText(str(reason))
        self._view.redraw()
        return True

    def add_marker(self, title="", *, key=None, frame=None, owner=None, **fields):
        """在实际呈现的帧落标。一个时刻允许多个不同 ID。"""
        if not self.sequence():
            return None
        try:
            mark = self.sequence().marker_for(key or identity(), self.position() if frame is None else frame,
                                             title=title, owner=owner, **fields)
        except EditConflict as error:
            self._tools.conflict(error)
            return None
        return self.request_edit("marker", value=mark)

    def jump_to_marker(self, key):
        if not self.sequence() or key not in self.sequence().marker_map:
            return False
        frame, visible = self.sequence().marker_at(key)
        if visible:
            self.jump_requested.emit(key, frame, self.sequence().revision)
        return visible

    def set_review_visible(self, visible=True):
        """显示或收起批注列表。筛选和标记内容分别保留。"""
        if not self.sequence():
            return False
        if not self._review:
            self._review = Review(self)
            self._layout.addWidget(self._review)
        self._review.setVisible(visible)
        self._view.lanes.review = self._review if visible else None
        self._view.redraw()
        return True

    def review_visible(self):
        return bool(self._review and not self._review.isHidden())

    def set_marker_filter(self, **criteria):
        """按 kind、owner、done 和 text 的交集筛选。无参数时清除筛选。"""
        if set(criteria)-{"kind", "owner", "done", "text"}:
            raise ValueError("未知标记筛选条件")
        if not self.set_review_visible():
            return ()
        review = self._review
        if not criteria:
            review.clear_filter()
        else:
            review.filters = dict(criteria)
            review._filter()
        return self.visible_markers()

    def visible_markers(self):
        if not self.sequence():
            return ()
        if self.review_visible():
            return tuple(row[2].id for row in self._review.model.rows)
        return tuple(m.id for m in self.sequence().markers)

    def select_marker(self, key):
        if not self.sequence() or key not in self.sequence().marker_map:
            return False
        self.set_review_visible()
        self._review.current = key
        self._review.cluster = None
        self._review.reload()
        return self._review.current == key

    def set_markers(self, markers, *, revision, operation_id=None):
        """宿主仅更新标记时，保留当前时间轴其余数据与视野。"""
        if not self.sequence():
            return False
        return self.set_sequence(replace(self.sequence(), markers=tuple(markers), revision=revision),
                                 operation_id=operation_id, readonly=self._tools.readonly)

    def set_drop_filter(self, callback):
        """可选的目标兼容性判定。最终插入命令始终交给宿主。"""
        self._accept_drop = callback

    def drop_target(self, span, frame, track_id, *, target="insert", owner=None):
        seq = self.sequence()
        if not seq or self._tools.readonly or self._tools.session.pending:
            return None
        track = seq.track_map.get(track_id)
        if (not track or track.locked or track.hidden or frame < seq.start or
                (owner is not None and (owner not in seq.clip_map or seq.clip_map[owner].locked))):
            return None
        cmd = MediaDrop(span, frame, track_id, seq.revision, target, owner)
        if self._accept_drop is not None and not self._accept_drop(cmd):
            return None
        return cmd

    def _drop_at(self, event):
        span = read_range(event.mimeData())
        if span is None or not self._view.lanes:
            return None
        pos = self._view.mapFrom(self, event.position())
        if not self._view.rect().contains(pos.toPoint()) or pos.x() < self._view.left():
            return None
        lane = self._view.lanes._row_at(pos)
        if not lane:
            return None
        return self.drop_target(span, self._view.frame_at(pos.x(), endpoint=True), lane[0])

    def set_effect_filter(self, callback):
        """宿主校验预设和目标是否适配。未提供判定时不接受效果拖放。"""
        self._effect_filter = callback

    def _effect_at(self, event, data):
        seq, lanes = self.sequence(), self._view.lanes
        if (not lanes or not seq or self._tools.readonly or self._tools.session.pending or not self._effect_filter):
            return None
        pos = self._view.mapFrom(self, event.position())
        if pos.x() < self._view.left() or not self._view.rect().contains(pos.toPoint()):
            return None
        for rect, clip in reversed(lanes.hits):
            if not rect.contains(pos):
                continue
            preset = data.preset
            span = ()
            if preset.kind == "transition":
                cut = min((clip.start, clip.end), key=lambda f: abs(lanes.x(f)-pos.x()))
                if abs(lanes.x(cut)-pos.x()) > 14:
                    return None
                row = self._tools.index.row_for.get(clip.id)
                pair = self._tools.index.visible(row, cut-1, cut+1)
                before = next((c for c in pair if c.end == cut), None)
                after = next((c for c in pair if c.start == cut), None)
                if not before or not after:
                    return None
                target = EffectTarget((before.id, after.id), seq.revision, cut=cut)
                pre = data.duration//2 if data.align == "center" else data.duration if data.align == "end" else 0
                span = (cut-pre, cut-pre+data.duration)
            else:
                target = EffectTarget((clip.id,), seq.revision, index=len(clip.effects))
            try:
                target.validate(seq, preset)
                if not self._effect_filter(preset, target):
                    return None
            except EditConflict:
                return None
            return rect, target, span
        return None

    def _effect_highlight(self, value):
        if self._view.lanes:
            self._view.lanes.effect_drop = value
            self._view.redraw()

    def dragEnterEvent(self, event):
        if self.sequence() and (read_range(event.mimeData()) or (self._effect_filter and read_effect(event.mimeData()))):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if effect := read_effect(event.mimeData()):
            value = self._effect_at(event, effect)
            self._effect_highlight(value)
            if value:
                _, target, span = value
                self._status.setText(tr(self, "media.effectDrop", name=effect.preset.title,
                                        target=" / ".join(target.clips), index=span or (target.index or 0)+1))
                event.acceptProposedAction()
            else:
                self._status.setText(tr(self, "media.blockedDrop"))
                event.ignore()
            return
        cmd = self._drop_at(event)
        if cmd:
            event.acceptProposedAction()
            self._status.setText(tr(self, "media.dropPreview", count=cmd.span.end-cmd.span.start,
                                    time=self._clock.timecode(cmd.frame), groups=len(cmd.span.channels)))
        else:
            self._status.setText(tr(self, "media.blockedDrop"))
            event.ignore()

    def dragLeaveEvent(self, event):
        self._effect_highlight(None)
        self._refresh()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        if effect := read_effect(event.mimeData()):
            value = self._effect_at(event, effect)
            self._effect_highlight(None)
            if value:
                self.effect_dropped.emit(effect.preset, value[1])
                event.acceptProposedAction()
            else:
                event.ignore()
            self._refresh()
            return
        cmd = self._drop_at(event)
        if cmd:
            self.insert_requested.emit(cmd)
            event.acceptProposedAction()
        else:
            event.ignore()
        self._refresh()

    def set_sources(self, assets, *, waves=()):
        """传入时间轴的素材元数据和可选 PeakBlock 映射。缩略图由信号按需请求。"""
        if self._content is None:
            self._content = TrackContent(self._view)
        self._content.set_sources(assets, waves)
        if self._view.lanes:
            self._view.lanes.content = self._content

    def put_thumbnail(self, request, image, *, actual_pts=None):
        return bool(self._content and self._content.images.put(request, image, actual_pts=actual_pts))

    def set_audio_expanded(self, track_id, expanded=True):
        """仅改变声道显示，不移动或复制原声实例。"""
        if not self.sequence() or track_id not in self.sequence().track_map:
            return False
        keys = self.viewport().lanes.expanded
        (keys.add if expanded else keys.discard)(track_id)
        self._view.redraw()
        return True

    def hideEvent(self, event):
        self.cancel_gesture()
        if self._content:
            self._content.images.clear()
            self._view.invalidate_layer()
        super().hideEvent(event)
