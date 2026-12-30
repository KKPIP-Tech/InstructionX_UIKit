# -*- coding: utf-8 -*-
"""带布局代次的通道、电平块与有界汇总。这里不调用 GUI 或音频设备。"""

from dataclasses import dataclass, field
from math import isfinite, log10, sqrt
from threading import Lock

from .edits import identity


@dataclass(frozen=True, slots=True)
class Channel:
    id: int
    name: str
    role: str = ""
    position: tuple | None = None

    def __post_init__(self):
        if type(self.id) is not int:
            raise ValueError("声道 ID 必须为整数")
        if self.position is not None:
            xyz = tuple(map(float, self.position))
            if len(xyz) != 3 or not all(map(isfinite, xyz)):
                raise ValueError("声道位置无效")
            object.__setattr__(self, "position", xyz)


@dataclass(frozen=True, slots=True)
class ChannelLayout:
    version: int
    channels: tuple
    name: str = ""
    sample_rate: int | None = None

    def __post_init__(self):
        channels = tuple(self.channels)
        if (type(self.version) is not int or self.version < 0 or len({c.id for c in channels}) != len(channels)
                or (self.sample_rate is not None and (type(self.sample_rate) is not int or self.sample_rate <= 0))):
            raise ValueError("声道布局无效")
        object.__setattr__(self, "channels", channels)

    @property
    def ids(self):
        return tuple(c.id for c in self.channels)


@dataclass(frozen=True, slots=True)
class MeterBlock:
    """按布局顺序提交绝对峰值、平方和、削波位与可选的末次削波绝对样本号。"""

    version: int
    first: int
    count: int
    peaks: tuple
    squares: tuple
    clips: tuple = ()
    last_clips: tuple = ()

    def __post_init__(self):
        if type(self.first) is not int or self.first < 0 or type(self.count) is not int or self.count < 1:
            raise ValueError("样本区间无效")
        object.__setattr__(self, "peaks", tuple(map(float, self.peaks)))
        object.__setattr__(self, "squares", tuple(map(float, self.squares)))
        if len(self.peaks) != len(self.squares) or any(not isfinite(v) or v < 0 for v in self.peaks+self.squares):
            raise ValueError("峰值或平方和无效")
        clips = tuple(self.clips) if self.clips else (False,)*len(self.peaks)
        last = tuple(self.last_clips) if self.last_clips else tuple(
            self.first+self.count-1 if hot else None for hot in clips)
        if (len(clips) != len(self.peaks) or len(last) != len(clips)
                or any((n is not None) != bool(hot) or
                       (hot and not (type(n) is int and self.first <= n < self.first+self.count))
                       for n, hot in zip(last, clips))):
            raise ValueError("削波采样位置无效")
        object.__setattr__(self, "clips", clips)
        object.__setattr__(self, "last_clips", last)


@dataclass(frozen=True, slots=True)
class PeakReset:
    version: int
    channels: tuple
    through: int
    operation_id: str = field(default_factory=identity)


def db(value):
    return 20*log10(value) if value > 0 else -float("inf")


@dataclass(frozen=True, slots=True)
class LevelReading:
    peak_db: float
    rms_db: float
    held_db: float
    last_clip: int | None
    last_sample: int


class _Buffer:
    def __init__(self, width):
        self.peak = [0.]*width
        self.squares = [0.]*width
        self.clip = [None]*width
        self.when = [0.]*width
        self.count = 0
        self.last = -1
        self.time = None

    def clear(self):
        for i in range(len(self.peak)):
            self.peak[i] = self.squares[i] = self.when[i] = 0.
            self.clip[i] = None
        self.count = 0
        self.last = -1
        self.time = None


class LevelInbox:
    """固定两个通道缓冲区。宿主工作线程提交已汇总块，GUI 线程交换并读取。"""

    def __init__(self, layout):
        self.version = layout.version
        self.width = len(layout.channels)
        self._lock = Lock()
        self._pending, self._out = _Buffer(self.width), _Buffer(self.width)
        self._next, self._time = 0, -float("inf")
        self._sealed = False

    def push(self, block, timestamp):
        """返回 False 表示布局已过期、区间重复或时钟回退。回调线程不直接进入 Python UI。"""
        if (block.version != self.version or len(block.peaks) != self.width
                or not self.width or not isfinite(timestamp)):
            return False
        with self._lock:
            if block.first < self._next or timestamp < self._time:
                return False
            self._time, self._next = timestamp, block.first+block.count
            stage = self._pending
            for i in range(self.width):
                if block.peaks[i] >= stage.peak[i]:
                    stage.peak[i] = block.peaks[i]
                    stage.when[i] = timestamp
                stage.squares[i] += block.squares[i]
                if block.clips[i]:
                    stage.clip[i] = block.last_clips[i]
            stage.count += block.count
            stage.last = self._next-1
            stage.time = timestamp
        return True

    def seal(self):
        """仅由消费线程在选定视频帧时调用。划定本次边界，后续生产者写入下一批。

        在取走前重复调用不覆盖已划定的批次。交换后上一次 take() 返回的借用缓冲失效。
        """
        if self._sealed:
            return False
        self._out.clear()
        with self._lock:
            self._out, self._pending = self._pending, self._out
        self._sealed = True
        return True

    def take(self):
        """消费已划定的批次或立即交换。返回值仅在下次 seal() 或 take() 前有效。"""
        if not self._sealed:
            self.seal()
        self._sealed = False
        return self._out


class LevelMonitor:
    """以单调时钟秒计算峰帽。刷新调用频率不参与保持与回落计算。"""

    def __init__(self, layout, now, *, hold=1.5, decay=20., timeout=.25, running=False):
        if not all(isfinite(v) and v >= 0 for v in (hold, decay, timeout)) or timeout <= 0:
            raise ValueError("监看时钟参数无效")
        self.layout, self.hold, self.decay, self.timeout = layout, hold, decay, timeout
        self.inbox = LevelInbox(layout)
        self.last = None
        self.started = now
        self._held, self._current, self._over = {}, {}, {}
        self._frozen = None
        self._paused = None
        self._running = running
        self.state = "waiting"
        self.pending = {}
        self._since = {}

    def set_paused(self, paused, now):
        if paused and self._paused is None:
            self.refresh(now)
            self._paused = now
            self.state = "paused"
        elif not paused and self._paused is not None:
            delta = now-self._paused
            if self.last is not None:
                self.last += delta
            self.started += delta
            if self._frozen is not None:
                self._frozen += delta
            self._delay(delta)
            self._paused = None
            self.refresh(now)

    def _delay(self, delta):
        for k, (level, start) in self._held.items():
            self._held[k] = level, start+delta

    def _cap(self, key, now):
        level, start = self._held[key]
        current = self._current[key][0]
        return max(current, level-max(0, now-start-self.hold)*self.decay)

    def refresh(self, now):
        if self._paused is not None:
            return self.state
        batch = self.inbox.take()
        if batch.count:
            if self._frozen is not None:
                self._delay(max(0, batch.time-self._frozen))
                self._frozen = None
            self._running = True
            self.last = batch.time
            for i, c in enumerate(self.layout.channels):
                key = c.id
                peak = db(batch.peak[i])
                rms = db(sqrt(batch.squares[i]/batch.count))
                previous = self._cap(key, batch.when[i]) if key in self._held else -float("inf")
                self._current[key] = peak, rms, batch.last
                if peak >= previous:
                    self._held[key] = peak, batch.when[i]
                if batch.clip[i] is not None:
                    self._over[key] = batch.clip[i]
                if key in self.pending:
                    event = self._since.get(key)
                    if event is None or peak >= event[0]:
                        self._since[key] = peak, batch.when[i]
        anchor = self.last if self.last is not None else self.started
        if self._running and now-anchor > self.timeout:
            if self._frozen is None:
                self._frozen = anchor+self.timeout
            self.state = "stalled"
        else:
            self.state = "waiting" if self.last is None else "receiving"
        return self.state

    def reading(self, channel, now):
        if channel not in self._current:
            return None
        t = self._frozen if self._frozen is not None else self._paused
        peak, rms, sample = self._current[channel]
        return LevelReading(peak, rms, self._cap(channel, t if t is not None else now),
                            self._over.get(channel), sample)

    def reset_request(self, ids=None):
        ids = tuple(dict.fromkeys(self.layout.ids if ids is None else ids))
        if not ids or any(k not in self._current or k in self.pending for k in ids):
            return None
        cmd = PeakReset(self.layout.version, ids, min(self._current[k][2] for k in ids))
        for k in ids:
            self.pending[k] = cmd
            self._since.pop(k, None)
        return cmd

    def acknowledge(self, command, *, accepted=True):
        if command.version != self.layout.version or any(self.pending.get(k) != command for k in command.channels):
            return False
        for k in command.channels:
            self.pending.pop(k)
            newer = self._since.pop(k, None)
            if accepted:
                if self._over.get(k, -1) <= command.through:
                    self._over.pop(k, None)
                self._held[k] = newer or (-float("inf"), self.last)
        return True
