# -*- coding: utf-8 -*-
"""多通道回放、实时监看和冻结窗口。读数始终来自采样源。"""

from __future__ import annotations

from collections import defaultdict
from math import isfinite
from threading import Lock
from time import monotonic_ns

from PySide6.QtCore import QTimer, Qt, Signal
from shiboken6 import isValid

from ._render.controls import ActionView
from ._reply import ui_reply
from ._signals import SECOND, SignalRing, aligned_traces, traces
from ._wave_scene import WaveScene
from .models import ClockMap, SignalBlock, SignalWindow, SourceToken


class _Input:
    """可由工作线程持有的入口，销毁后拒收，不调用任何 Qt 绘制接口。"""

    def __init__(self, clock, callback):
        self.clock = clock
        self.ring = None
        self._post = ui_reply(callback)
        self._lock = Lock()
        self._active = self._pending = False
        self._next = 0

    def listen(self, active):
        with self._lock:
            self._active = active

    def ready(self):
        with self._lock:
            self._pending = False
            return self._active

    def push(self, block):
        ring = self.ring
        if ring is None or not ring.submit(block, self.clock()):
            return False
        # 同一入口只保留一个待处理通知。不让短块或多路单样本输入淹没事件队列。
        with self._lock:
            if not self._active or self._pending or ring is not self.ring:
                return True
            stamp = monotonic_ns()
            if stamp < self._next:
                return True
            self._next = stamp + 5_000_000
            self._pending = True
        self._post()
        return True

    def close(self):
        self.listen(False)
        old, self.ring = self.ring, None
        if old is not None:
            old.close()


class WaveformView(WaveScene, ActionView):
    """多通道生理波形。文件入口与实时入口互斥，构造时不启动设备或定时器。"""

    visible_range_changed = Signal(object)
    input_changed = Signal(object)
    sample_selected = Signal(object)
    event_selected = Signal(object)

    def __init__(self, parent=None, *, clock=monotonic_ns, backend="auto"):
        super().__init__(parent, backend=backend)
        self._input = _Input(clock, self._incoming)
        self.destroyed.connect(self._input.close)
        self._clock = clock
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._window = self._clock_map = None
        self._last_drawn = None
        self._series = {}
        self._serial = 0
        self._style = "scroll"
        self._watch = "file"
        self._status = "waiting"
        self._offline = False
        self._states = {}
        self._start = 0
        self._duration = self._requested_duration = 10 * SECOND
        self._gain = 1.
        self._gains = {}
        self._selected = ()
        self._source_label = ""
        self._latency = 150_000_000
        self._silence = 500_000_000
        self._playing = None
        self._rate = 1.
        self._cursor = self._drag = self._overview = self._track = None
        self._plots = []
        self._event_index, self._event_hits = {}, []
        self._layer_tool = None
        self._last_epoch = -1
        self._notify_key = None

    def _create_surface(self):
        if self._requested == "canvas":
            return super()._create_surface()
        from ._render.wave_device import WaveSurface
        return WaveSurface(self)

    @property
    def backend(self):
        if self._surface is not None and self._requested == "auto":
            return "rhi"
        return super().backend

    @property
    def document(self):
        return self._window

    @property
    def visible_range(self):
        return self._start, self._start + self._duration

    @property
    def input_state(self):
        return self._status

    @property
    def viewing_mode(self):
        return self._watch

    @property
    def mode(self):
        return self._style

    @property
    def gain(self):
        return self._gain

    def stream_status(self):
        ring = self._input.ring
        if ring is None:
            return {}
        _, heads, loss = ring.status()
        return dict(channels=dict(self._states), counters=loss, clock=self._clock_map is not None,
                    latest={k: head[-1] for k, head in heads.items()})

    def set_source_label(self, label):
        self._source_label = str(label)
        self._refresh()

    def _reset(self):
        self._input.close()
        self._last_drawn = None
        self._window = self._playing = self._cursor = self._drag = None
        self._duration = self._requested_duration
        self._clock_map = None
        self._offline = False
        self._status = "waiting"
        self._states.clear()
        self._start = self._serial = 0
        self._series.clear()
        self._plots.clear()
        self._event_index.clear()
        self._event_hits.clear()
        self._notify_key = None
        self._timer.stop()
        if self._layer_tool is not None:
            self._layer_tool.reset()

    def set_document(self, data: SignalWindow | SignalBlock | None):
        """切至文件查看。先检查新数据，再释放前一来源。"""
        if isinstance(data, SignalBlock):
            data = SignalWindow((data,))
        if data is not None and not isinstance(data, SignalWindow):
            raise TypeError("signal")
        series = traces(data)
        self._reset()
        self._watch = "file"
        self._window, self._series = data, series
        if data is not None:
            self._start = data.start_ns
            self._duration = self._bounded_duration(self._requested_duration)
            self._status = "file"
            index = defaultdict(list)
            for i, event in enumerate(data.annotations):
                index[event.channel].append((event.time_ns, i))
            self._event_index = {key: sorted(values) for key, values in index.items()}
        self._changed()

    def clear(self):
        self.set_document(None)

    def bind_source(self, token: SourceToken, *, clock_map: ClockMap | None = None,
                    history_seconds=60., capacity=8192, max_bytes=128 << 20,
                    delayed_ms=150, silent_ms=500):
        """新代次替换旧输入。返回可从生产线程调用的块接收函数。"""
        if not isinstance(token, SourceToken) or token.epoch <= self._last_epoch:
            raise ValueError("epoch")
        if not 0 < delayed_ms < silent_ms or (clock_map is not None and not isinstance(clock_map, ClockMap)):
            raise ValueError("clock")
        ring = SignalRing(token, capacity=capacity, duration_ns=int(history_seconds * SECOND),
                          max_bytes=max_bytes)
        self._reset()
        self._clock_map = clock_map
        self._input.ring = ring
        self._last_epoch = token.epoch
        self._latency, self._silence = round(delayed_ms*1e6), round(silent_ms*1e6)
        self._watch = "live"
        self._connected_ns = self._clock()
        self._sync_timer()
        self._changed()
        return self._input.push

    def push_block(self, block: SignalBlock):
        """生产端只进行有界入队和归属检查，不按样本投递界面事件。"""
        return self._input.push(block)

    def disconnect_source(self):
        """明确失联。保留最后画面，重新连接须使用新代次。"""
        if self._input.ring is not None:
            self._input.ring.stop()
            self._offline = True
            self._tick()
            self._sync_timer()

    def _check_input(self, now):
        _, heads, _ = self._input.ring.status()
        states = {}
        for key, (_, _, _, arrival, source_time) in heads.items():
            age = now - (self._clock_map.local(source_time) if self._clock_map else arrival)
            states[key] = ("offline" if self._offline else "silent" if now-arrival >= self._silence
                           else "delayed" if age > self._latency else "live")
        status = next((key for key in ("offline", "silent", "delayed", "live") if key in states.values()),
                      "offline" if self._offline else "silent" if now-self._connected_ns >= self._silence
                      else "waiting")
        if (status, states) != (self._status, self._states):
            self._status, self._states = status, states
            self.input_changed.emit(self.stream_status())
            self._refresh()

    def _take(self, *, follow=True):
        ring = self._input.ring
        if ring is None:
            return
        if self._serial != ring.status()[0]:
            self._serial, self._window = ring.snapshot()
            self._series = aligned_traces(self._window, self._series)
        if follow and self._window is not None:
            self._start = self._window.end_ns - self._duration

    def _incoming(self):
        if self._input.ready() and self._running():
            self._tick()

    def _tick(self):
        now = self._clock()
        ring = self._input.ring
        if ring is not None:
            self._check_input(now)
            if self._watch == "live" and self._serial != ring.status()[0]:
                self._take()
                self._changed()
            elif self._status in ("silent", "delayed") and self._layer_tool and self._layer_tool.visible:
                if getattr(self, "_last_hint", -1) != now//100_000_000:
                    self._last_hint = now//100_000_000
                    self._refresh()
        elif self._playing is not None and self._window is not None:
            clock, start = self._playing
            end = start + round((now-clock) * self._rate)
            if end >= self._window.end_ns:
                self._playing = None
                self._sync_timer()
                end = self._window.end_ns
            self._start = end - self._duration
            self._changed()

    def _sync_timer(self):
        active = self._running()
        live = active and self._input.ring is not None and not self._offline
        self._input.listen(live and self._watch == "live")
        if live or (active and self._playing is not None):
            # 实时由数据到达唤醒。保留定时检查以发现断流、延迟和最后一个被合并的块。
            period = 20 if live else 12
            if not self._timer.isActive() or self._timer.interval() != period:
                self._timer.start(period)
        else:
            self._timer.stop()

    def on_ui_deactivated(self):
        super().on_ui_deactivated()
        if (timer := getattr(self, "_timer", None)) is not None and isValid(timer):
            self._input.listen(False)
            timer.stop()

    def on_ui_activated(self):
        super().on_ui_activated()
        self._tick()
        self._sync_timer()

    def _changed(self):
        self._refresh()
        window = self._window
        state = self._watch, self._style, self.visible_range, self._serial
        if self._notify_key == state:
            return
        self._notify_key = state
        start, stop = self.visible_range
        positions = {}
        for key, series in self._series.items():
            samples = series.sample_bounds((start, stop))
            if samples is not None:
                positions[key] = samples
        self.visible_range_changed.emit(dict(span=(start, stop), samples=positions, mode=self._watch,
                                             style=self._style, token=window.token if window else None))

    def set_channels(self, keys=()):
        self._selected = tuple(dict.fromkeys(keys))
        self._refresh()

    def set_mode(self, style):
        if style not in ("scroll", "sweep"):
            raise ValueError("mode")
        self._style = style
        self._changed()

    def set_gain(self, value, *, channel=None):
        if not isfinite(value) or not .01 <= value <= 100:
            raise ValueError("gain")
        if channel is None:
            self._gain = float(value)
        else:
            self._gains[channel] = float(value)
        self._refresh()

    def set_window(self, seconds):
        if not isfinite(seconds) or not .001 <= seconds <= 86400:
            raise ValueError("window")
        self._set_duration(round(seconds * SECOND))

    def _bounded_duration(self, duration):
        # 历史文件有确切的半开区间。实时缓冲刚接入或被覆盖时仍保留宿主指定的窗宽。
        if self._window is not None and self._input.ring is None:
            return min(duration, self._window.end_ns - self._window.start_ns)
        return duration

    def _set_duration(self, requested, anchor=0.):
        duration = self._bounded_duration(requested)
        start = self._start + round((self._duration - duration) * anchor)
        self._requested_duration = requested
        self._duration = duration
        if self._watch == "live":
            self._take()
        elif self._window is not None:
            self._start = self._clamped(start)
            if self._playing is not None:
                self._playing = self._clock(), self._start + duration
        self._changed()

    def _zoom_floor(self):
        return 1_000_000

    def _zoom(self, factor, anchor=0.):
        minimum = min(self._duration, self._zoom_floor())
        duration = self._bounded_duration(min(86400 * SECOND, max(minimum, round(self._duration * factor))))
        if duration == self._duration:
            return False
        self._set_duration(duration, anchor)
        return True

    def _clamped(self, stamp):
        return max(self._window.start_ns, min(stamp, self._window.end_ns - self._duration))

    def seek(self, stamp_ns):
        if self._window is None:
            return
        self._playing = None
        self._start = self._clamped(int(stamp_ns))
        if self._input.ring is not None:
            self._watch = "review"
        self._sync_timer()
        self._changed()

    def seek_event(self, index):
        """在原时轴定位事件并发布所属通道的源样本。缺口内不会用相邻样本代替。"""
        win = self._window
        if win is None or type(index) is not int or not 0 <= index < len(win.annotations):
            return False
        event = win.annotations[index]
        self._position_event(event)
        if self._window is not win:
            return False
        return self._select_event(index)

    def _position_event(self, event):
        self.seek(event.time_ns-self._duration//2)

    def _select_event(self, index):
        win = self._window
        event = win.annotations[index]
        data = self._series.get(event.channel)
        sample = data.sample_at(event.time_ns) if data else None
        self.event_selected.emit(dict(token=win.token, index=index, event=event, sample=sample))
        return True

    def play(self, speed=1.):
        if self._window is None or self._input.ring is not None:
            return
        if not isfinite(speed) or not .01 <= speed <= 100:
            raise ValueError("speed")
        self._rate = speed
        self._watch = "file"
        end = self.visible_range[1]
        if end >= self._window.end_ns:
            end = self._window.start_ns
        self._playing = self._clock(), end
        self._sync_timer()
        self._tick()

    def _remember_window(self):
        if self._input.ring is not None and self._window is not None:
            # 仅保留上一幅已绘窗口的不可变块引用，绝不从生产端再取一份更新覆盖它。
            self._last_drawn = self._serial, self._window, self._start, self._duration

    def _submitted(self):
        if self.sender() is self._surface and self._surface is not None and self._surface.painted == self._version:
            self._remember_window()
        super()._submitted()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._surface is None:
            self._remember_window()

    def freeze(self):
        """锁定最后一次绘制的实时窗口，后台输入和失联计时继续。"""
        if self._watch == "live":
            if self._last_drawn is None:
                # 首帧尚未绘制时仍支持宿主先灌入历史块，再冻结并显示。
                self._take()
            else:
                serial, window, self._start, self._duration = self._last_drawn
                self._requested_duration = self._duration
                if self._window is not window:
                    self._window = window
                    self._serial = serial
                    self._series = aligned_traces(window)
        self._playing = None
        self._watch = "frozen"
        self._sync_timer()
        self._changed()

    def follow_latest(self):
        self._playing = None
        self._watch = "live" if self._input.ring is not None else "file"
        if self._watch == "live":
            self._take()
        elif self._window:
            self._start = self._clamped(self._window.end_ns)
        if self._layer_tool is not None:
            self._layer_tool.reset()
        self._sync_timer()
        self._changed()

    def sample_at(self, channel, time_ns):
        data = self._series.get(channel)
        return data.sample_at(time_ns) if data is not None else None

    def _action(self, key):
        if key in ("scroll", "sweep"):
            self.set_mode(key)
        elif key == "freeze":
            if self._watch in ("frozen", "review"):
                self.follow_latest()
            else:
                self.freeze()
        elif key == "play":
            if self._input.ring is not None:
                self.follow_latest()
            elif self._playing is None:
                self.play(self._rate)
            else:
                self.freeze()
        elif key == "window":
            choices = [(v, self._text("window", seconds=v)) for v in (.5, 1, 2.5, 5, 10, 20, 30, 60)]
            self._choice(key, choices, self._duration / SECOND, self.set_window)
        elif key == "gain":
            self._choice(key, [(v, f"{v:g} ×") for v in (.25, .5, 1, 2, 4, 8)], self._gain, self.set_gain)
