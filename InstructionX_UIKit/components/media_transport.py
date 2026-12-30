# -*- coding: utf-8 -*-
"""受宿主时钟驱动的播放控制条。拖动只扫读，松手才请求定位。"""

from PySide6.QtCore import QEvent, Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..icons import get_icon
from ..media._rows import responsive_body
from ..media.timing import CommandQueue, FrameClock, rational
from ..theme import T, ThemeManager, set_font, set_property
from .combo_box import ComboBox
from .icon_button import IconButton
from .segmented import SegmentedControl
from .slider import Slider


class _SeekSlider(Slider):
    """鼠标和触控共用按下点到两端的映射，原地松手不损失帧精度。"""

    def cancel_drag(self):
        # QAbstractSlider 在松手时会把位置写回 value。先撤回预览，再静默结束手势。
        active = self.isSliderDown()
        self._touch_anchor = self._finger = None
        if active:
            with QSignalBlocker(self):
                self.setSliderPosition(self.value())
                self.setSliderDown(False)
        return active

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setSliderDown(True)
            self._touch_position(event.position().toPoint(), begin=True)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._touch_position(event.position().toPoint())
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isSliderDown():
            self._touch_position(event.position().toPoint())
            self._touch_anchor = None
            self.setSliderDown(False)
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class MediaTransport(QWidget):
    """控制条没有播放定时器。宿主接收命令并回填实际命中的位置与状态。"""

    command_requested = Signal(object)
    play_requested = Signal(object)
    pause_requested = Signal(object)
    step_requested = Signal(object)
    seek_requested = Signal(object)
    scrubbed = Signal(object)
    scrub_cancelled = Signal()
    activity_changed = Signal(bool)

    _modes = ("once", "repeat", "section")
    _actions = ("play", "pause", "stop", "step", "seek", "mode", "volume", "speed", "fullscreen")

    def __init__(self, parent=None, *, compact=False, inline=False):
        super().__init__(parent)
        self._queue = CommandQueue()
        self._confirmed_frame = self._confirmed_play = self._confirmed_status = 0
        self._clock = FrameClock(1)
        self._frame = self._length = 0
        self._pts = self._preview = self._target = None
        self._playing = self._live = self._active = False
        self._mode, self._loop = "once", None
        self._status = self._reason = ""
        self._capabilities = set(self._actions)
        self._volume = self._speed = 1
        self._inline = bool(inline)
        self._compact = compact or self._inline
        self._slim = None
        self._icons = {}
        self._speeds = ()
        self._layout = QHBoxLayout(self) if self._inline else QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(T("layout.inline.gap"))
        self._title = self._label("title.sm")
        self._source_name = ""
        self._name = self._label()
        self._name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._name.installEventFilter(self)
        set_property(self._name, "role", "secondary")
        bind_text(self._title, "media.transport")
        self._modes_view = SegmentedControl(parent=self)
        bind_text(self._modes_view, "media.playMode", "accessibleName")
        self._modes_view.currentChanged.connect(self._mode_requested)
        if not self._inline:
            self._row(self._title, self._name, self._modes_view, adaptive=True)
        self._time = self._label("md" if self._inline else "display", True)
        self._count = self._label("sm", not self._inline)
        self._seek = _SeekSlider(parent=self)
        self._seek.set_tip_enabled(False)
        self._seek.setTracking(False)
        self._seek.setLayoutDirection(Qt.LeftToRight)
        bind_text(self._seek, "media.seek", "accessibleName")
        self._seek.sliderMoved.connect(self._scrub)
        self._seek.valueChanged.connect(self._seek_to)
        self._seek.sliderReleased.connect(self._released)
        self._seek.installEventFilter(self)
        self._layout.addWidget(self._seek, int(self._inline))
        self._first = self._label()
        self._duration = self._label()
        if not self._inline:
            self._row(self._first, None, self._duration)
        self._volume_view = Slider(parent=self)
        self._volume_view.setMaximumWidth(T("layout.control.h.md")*4)
        self._volume_view.setTracking(False)
        self._volume_view.valueChanged.connect(self._volume_requested)
        bind_text(self._volume_view, "media.volume", "accessibleName")
        self._speed_view = ComboBox(parent=self)
        bind_text(self._speed_view, "media.speed", "accessibleName")
        self._speed_view.activated.connect(self._speed_requested)
        self.set_speeds((0.25, 0.5, 1, 1.5, 2))
        for key in ("mute", "previous", "stop", "play", "next", "repeat", "fullscreen"):
            btn = IconButton(variant="primary" if key == "play" else "default",
                             size="lg" if key == "play" else "md", shape="circle", parent=self)
            btn.clicked.connect(self._clicked)
            self._icons[key] = btn
        b = self._icons
        self._note, self._fps = self._label(), self._label()
        self._note.setWordWrap(True)
        if self._inline:
            self._row(b["previous"], b["play"], b["next"], self._duration)
            for w in (self._title, self._name, self._modes_view, self._count, self._first, self._note, self._fps,
                      b["mute"], self._volume_view, b["repeat"], b["stop"], self._speed_view, b["fullscreen"]):
                w.hide()
        else:
            self._row(b["mute"], self._volume_view, None, b["previous"], b["stop"], b["play"],
                      b["next"], b["repeat"], None, self._speed_view, b["fullscreen"], adaptive=True)
            self._row(self._note, None, self._fps)
            self._layout.insertStretch(1, 1)
            self._layout.insertStretch(self._layout.count()-1, 1)
        ThemeManager.instance().theme_changed.connect(self._reload_icons)
        watch(self)
        self._retranslate()

    def _label(self, scale="sm", center=False):
        out = QLabel(self)
        out.setTextFormat(Qt.PlainText)
        set_font(out, scale, "medium" if scale != "sm" else "regular")
        if center:
            out.setAlignment(Qt.AlignCenter)
            self._layout.addWidget(out)
        return out

    def _row(self, *children, adaptive=False):
        row = responsive_body(self._layout, stretch=0) if adaptive else QHBoxLayout()
        row.setSpacing(T("layout.inline.gap"))
        for child in children:
            if child is None:
                row.addStretch(1)
            else:
                row.addWidget(child, int(child is self._name))
        if not adaptive:
            self._layout.addLayout(row)

    def eventFilter(self, watched, event):
        if watched is self._name and event.type() in (QEvent.Resize, QEvent.FontChange):
            self._show_name()
        elif watched is getattr(self, "_seek", None) and event.type() in (
                QEvent.Hide, QEvent.TouchCancel, QEvent.UngrabMouse, QEvent.WindowDeactivate,
                QEvent.EnabledChange):
            self.cancel_scrub()
        return super().eventFilter(watched, event)

    def _show_name(self):
        label = self._name
        label.setText(label.fontMetrics().elidedText(self._source_name, Qt.ElideMiddle, label.width()))

    def _retranslate(self):
        self._modes_view.set_items([tr(self, "media."+k) for k in self._modes], emit=False)
        self._reload_icons()
        self._refresh()

    def _play_action(self):
        pending = self._queue.pending.get("transport")
        playing = pending.kind == "play" if pending else self._playing
        return "pause" if playing else "play"

    def _reload_icons(self):
        for key, button in self._icons.items():
            action = key
            icon = {"previous": "skip-prev", "next": "skip-next",
                    "fullscreen": "expand", "stop": "square"}.get(key, key)
            if key == "play" and self._play_action() == "pause":
                action = icon = "pause"
            if key == "mute":
                icon = "sound-high" if self._volume else "sound-off"
                action = "mute" if self._volume else "unmute"
            color = T("color.on.primary" if key == "play" else "color.text.primary")
            button.set_icon(get_icon(icon, color=color))
            label = tr(self, "media."+action)
            button.setAccessibleName(label)
            button.setToolTip(label)

    def set_capabilities(self, capabilities, *, reason=""):
        """只启用明确允许的动作。可独立禁用定位、逐帧、变速、音量等能力。"""
        self._capabilities = set(capabilities)
        for domain, command in tuple(self._queue.pending.items()):
            if command.kind not in self._capabilities:
                del self._queue.pending[domain]
        self._reason = str(reason)
        self._reload_icons()
        self._arrange()
        self._refresh()

    def set_speeds(self, values):
        speeds = tuple(map(rational, values))
        if any(v == 0 for v in speeds):
            raise ValueError("倍速不能为零")
        self._speeds = speeds
        self._speed_view.set_items([f"{float(v):g} ×" for v in speeds])
        self._speed_view.setCurrentIndex(speeds.index(self._speed) if self._speed in speeds else -1)
        pending = self._queue.pending.get("speed")
        if pending and pending.value not in speeds:
            del self._queue.pending["speed"]
            self._refresh()

    def set_state(self, *, length, frame_rate, position=0, epoch=None, playing=False,
                  live=False, status="", loop_span=None, mode="once", name="", pts=(), playback_id=None,
                  offset=0, drop_frame=False):
        """载入完整时钟快照。长度用帧数，循环用左闭右开帧号，直播可不传总帧数。"""
        clock = FrameClock(frame_rate, pts, offset=offset, drop_frame=drop_frame)
        if ((length is not None and (type(length) is not int or length < 0))
                or (clock.pts and length != len(clock.pts)) or type(position) is not int
                or position < 0 or (length is not None and position >= max(1, length))):
            raise ValueError("帧数与位置无效")
        if status not in ("", "buffering", "ended", "offline", "seeking"):
            raise ValueError("播放状态无效")
        if mode not in self._modes or (mode == "section" and not loop_span):
            raise ValueError("循环模式无效")
        if loop_span is not None:
            a, b = loop_span
            if not (type(a) is int and type(b) is int and 0 <= a < b and (length is None or b <= length)):
                raise ValueError("循环范围无效")
        if epoch is None:
            epoch = self._queue.epoch + 1
        elif epoch < self._queue.epoch:
            return False
        self._queue.reset(epoch, playback_id)
        cancelled = self._seek.cancel_drag()
        self._preview = self._target = None
        with QSignalBlocker(self._seek):
            self._seek.setRange(0, max(0, min((length or 0) - 1, 2**30)))
        self._clock, self._length, self._frame = clock, length, position
        self._pts = clock.at(position) if length != 0 else None
        self._playing, self._live, self._status = playing, live, status
        self._mode, self._loop = mode, tuple(loop_span) if loop_span else None
        self._arrange()
        self._source_name = str(name)
        self._name.setAccessibleName(self._source_name)
        self._name.setToolTip(self._source_name)
        self._show_name()
        self._reload_icons()
        self._refresh()
        if cancelled:
            self.scrub_cancelled.emit()
        return True

    def set_position(self, frame, *, epoch=None, pts=None, playing=None, status=None, playback_id=None):
        """来自宿主的实际呈现帧。异步请求回执应使用 acknowledge。"""
        if playback_id is not None and playback_id != self._queue.playback_id:
            return False
        if epoch is not None and epoch != self._queue.epoch:
            return False
        if type(frame) is not int or frame < 0 or (self._length is not None and frame >= self._length):
            return False
        self._pts = self._clock.at(frame) if pts is None else rational(pts)
        changed = self._frame != frame
        self._frame = frame
        if playing is not None and playing != self._playing:
            self._playing = playing
            self._reload_icons()
            changed = True
        if status is not None and status != self._status:
            self._status = status
            changed = True
        if changed:
            self._refresh()
        return True

    def playback_id(self):
        """返回当前播放域。多个组件可由宿主绑定到同一时钟。"""
        return self._queue.playback_id

    def sender_id(self):
        """返回当前组件的命令来源标识，跨素材和世代保持不变。"""
        return self._queue.sender_id

    def position(self):
        return self._frame

    def presented_pts(self):
        return self._pts

    def is_playing(self):
        return self._playing

    def loop_span(self):
        return self._loop

    def mode(self):
        return self._mode

    def request(self, kind, value=None):
        """无键位的动作入口。返回请求对象，无法执行时返回 None。"""
        if kind not in self._capabilities or kind not in self._actions or self._length == 0:
            return None
        domain = kind
        if kind in ("step", "seek"):
            if not self._length or type(value) is not int:
                return None
            if kind == "step" and (not value or not 0 <= self._frame + value < self._length):
                return None
            if kind == "seek":
                value = min(self._length - 1, max(0, value))
            domain = "position"
        elif kind in ("play", "pause", "stop"):
            domain = "transport"
        elif kind == "mode" and (not self._length or value not in self._modes
                                  or (value == "section" and not self._loop)):
            return None
        elif kind == "volume" and not 0 <= value <= 1:
            return None
        elif kind == "speed" and value not in self._speeds:
            return None
        cmd = self._queue.request(kind, value, domain=domain)
        if domain == "position":
            self._target = value if kind == "seek" else self._frame + value
        if domain == "transport":
            self._reload_icons()
        self._refresh()
        self.command_requested.emit(cmd)
        if kind in ("play", "pause", "seek", "step"):
            getattr(self, kind + "_requested").emit(cmd)
        return cmd

    def acknowledge(self, command, *, frame=None, playing=None, pts=None, error="", status=""):
        """仅消费对应域最后一次请求。拒绝时传入原因，保留原确认态。"""
        if frame is not None and (type(frame) is not int or frame < 0 or
                                  (self._length is not None and frame >= self._length)):
            return False
        if not error and pts is not None:
            try:
                pts = rational(pts)
            except (TypeError, ValueError, OverflowError, ZeroDivisionError):
                return False
        if not self._queue.accept(command):
            return False
        if not error:
            if command.kind in ("mode", "speed", "volume"):
                setattr(self, "_" + command.kind, command.value)
            if command.domain in ("position", "transport"):
                # 暂停回执可能只带播放状态，定位回执也可能包含播放状态。
                # 按字段保留最新的确认，避免晚到的一侧覆盖另一侧已生效的值。
                serial = command.request_id
                located = frame is not None or pts is not None
                update_frame = located and serial > self._confirmed_frame
                update_play = playing is not None and serial > self._confirmed_play
                if (located or playing is not None) and not (update_frame or update_play):
                    self._reload_icons()
                    self._refresh()
                    return False
                if update_frame:
                    self._confirmed_frame = serial
                else:
                    frame, pts = None, self._pts
                if update_play:
                    self._confirmed_play = serial
                if serial > self._confirmed_status:
                    self._confirmed_status = serial
                else:
                    status = None
                self.set_position(self._frame if frame is None else frame,
                                  playing=playing if update_play else None, pts=pts, status=status)
        self._reload_icons()
        self._refresh()
        if error:
            self._set_note(str(error))
        return True

    def _clicked(self):
        key = next(k for k, btn in self._icons.items() if btn == self.sender())
        if key == "play":
            self.request(self._play_action())
        elif key in ("next", "previous"):
            self.request("step", 1 if key == "next" else -1)
        elif key == "repeat":
            self.request("mode", "repeat" if self._mode == "once" else "once")
        elif key == "mute":
            self.request("volume", 0 if self._volume else 1)
        else:
            self.request(key)

    def _mode_requested(self, index):
        if not self.request("mode", self._modes[index]):
            self._refresh()

    def _speed_requested(self, index):
        self.request("speed", self._speeds[index])

    def _volume_requested(self, value):
        self.request("volume", value / 100)

    def _frame_for_slider(self, value):
        return round(rational(value) * ((self._length or 1)-1) / max(1, self._seek.maximum()))

    def cancel_scrub(self):
        """取消正在进行的定位预览。保留宿主已确认的位置和播放状态。"""
        if not self._seek.cancel_drag():
            return False
        self._preview = None
        self._refresh()
        self.scrub_cancelled.emit()
        return True

    def _scrub(self, value):
        frame = self._preview = self._frame_for_slider(value)
        time = self._clock.timecode(frame)
        self._set_note(tr(self, "media.previewAt", time=time))
        if self._inline:
            self._time.setText(time)
        self.scrubbed.emit(frame)

    def _set_note(self, text):
        self._note.setText(text)
        if self._inline:
            self._seek.setAccessibleDescription(text)
            self._seek.setToolTip(text)

    def _released(self):
        preview, self._preview = self._preview, None
        # 松手位置与拖动前相同，Qt 不发 valueChanged，但播放中的时钟可能已前进。
        if self._seek.sliderPosition() == self._seek.value():
            if preview is not None and preview != self._frame:
                self.request("seek", preview)
            else:
                self._refresh()

    def _seek_to(self, value):
        self.request("seek", self._frame_for_slider(value))

    def _refresh(self):
        pending = self._queue.pending
        valid = self._length != 0
        known = bool(self._length)
        caps = self._capabilities
        self._modes_view.set_current(self._modes.index(self._mode), animate=False, emit=False)
        self._modes_view.setEnabled(known and "mode" in caps)
        self._modes_view.set_item_enabled(2, self._loop is not None)
        shown = self._preview if self._inline and self._preview is not None else self._frame
        self._time.setText(self._clock.timecode(shown) if valid else "—")
        live = tr(self, "media.liveStream") if self._live else ""
        if known and (not self._live or "seek" in caps):
            count = tr(self, "media.frameCount", index=self._frame, count=self._length)
            self._count.setText("  ·  ".join(filter(None, (live, count))))
            self._duration.setText(self._clock.timecode(self._length))
        else:
            self._count.setText(live or tr(self, "media.unknown"))
            self._duration.setText(live if self._inline else "")
        self._first.setText(self._clock.timecode(0) if known else "")
        self._seek.setEnabled(known and "seek" in caps)
        if "position" not in pending:
            self._target = None
        if not self._seek.isSliderDown() and known:
            cursor = self._frame if self._target is None else self._target
            with QSignalBlocker(self._seek):
                self._seek.setValue(round(cursor * self._seek.maximum()/max(1, self._length-1)))
        if not self._volume_view.isSliderDown():
            with QSignalBlocker(self._volume_view):
                self._volume_view.setValue(round(100*self._volume))
        self._speed_view.setCurrentIndex(self._speeds.index(self._speed) if self._speed in self._speeds else -1)
        self._speed_view.setEnabled(valid and "speed" in caps and bool(self._speeds))
        self._volume_view.setEnabled(valid and "volume" in caps)
        for key, enabled in {
            "previous": known and "step" in caps and self._frame > 0,
            "next": known and "step" in caps and self._frame+1 < self._length,
            "repeat": known and "mode" in caps, "stop": "stop" in caps,
            "mute": "volume" in caps, "fullscreen": "fullscreen" in caps,
            "play": self._play_action() in caps,
        }.items():
            self._icons[key].setEnabled(valid and enabled)
        state = self._status or ("playing" if self._playing else "paused")
        if not valid:
            state = "noMedia"
        elif pending:
            state = "clockWait"
        notes = []
        if self._target is not None:
            notes.append(tr(self, "media.clockTarget", time=self._clock.timecode(self._target)))
        if "transport" in pending:
            action = tr(self, "media."+pending["transport"].kind)
            notes.append(tr(self, "media.clockAction", action=action))
        if not notes:
            notes.append(tr(self, "media."+state))
        if valid and (not known or "seek" not in caps):
            notes.append(self._reason or tr(self, "media.noSeek"))
        if not self._seek.isSliderDown():
            self._set_note("  ·  ".join(notes))
        rate_key = "media.fpsDrop" if self._clock.drop_frame else "media.fps"
        self._fps.setText(tr(self, rate_key, rate=str(self._clock.rate)) if valid else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self):
        slim = self._compact or self.width() < T("layout.control.h.md")*20
        direct = self._live and (not self._length or "seek" not in self._capabilities)
        for widget in (self._name, self._volume_view, self._icons["mute"], self._icons["fullscreen"],
                       self._speed_view, self._fps):
            widget.setVisible(not slim)
        self._icons["repeat"].setVisible(not slim and not direct)
        for key in ("next", "previous"):
            self._icons[key].setVisible(not direct or bool(self._length and "step" in self._capabilities))
        self._seek.setVisible(not direct)
        self._first.setVisible(not direct and not self._inline)
        self._duration.setVisible(not direct or self._inline)
        if self._slim != slim:
            self._slim = slim
            margin = 0 if slim else T("layout.gutter")
            self._layout.setContentsMargins(margin, 0, margin, 0)
        self._title.setVisible(not self._compact and self.width() >= T("layout.control.h.md")*14)
        self._modes_view.setVisible(not self._compact and not direct and self.width() >= T("layout.control.h.md")*10)

    def on_ui_deactivated(self):
        self.cancel_scrub()
        if self._active:
            self._active = False
            self.activity_changed.emit(False)

    def on_ui_activated(self):
        if not self._active and self.isVisible():
            self._active = True
            self.activity_changed.emit(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.on_ui_deactivated()

    def showEvent(self, event):
        super().showEvent(event)
        self.on_ui_activated()
