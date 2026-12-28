# -*- coding: utf-8 -*-
"""媒体时钟的有理数运算。项目、源和采样时刻仅由宿主显式映射。"""

from dataclasses import dataclass
from fractions import Fraction
from math import floor
from uuid import uuid4


def rational(value):
    """保留整数和有理数的精度，避免把十进制输入先展开为二进制误差。"""
    if isinstance(value, MediaTime):
        return value.seconds
    if isinstance(value, bool):
        raise TypeError("时间须为数值")
    return Fraction(str(value)) if isinstance(value, float) else Fraction(value)


@dataclass(frozen=True, slots=True)
class MediaTime:
    """时间以 ticks × num / den 秒表示。负时间允许，时基始终为正。"""

    ticks: int
    num: int = 1
    den: int = 1
    domain: str = "project"

    def __post_init__(self):
        if not all(type(n) is int for n in (self.ticks, self.num, self.den)):
            raise TypeError("时间刻度和时基须为整数")
        if self.num <= 0 or self.den <= 0 or not self.domain:
            raise ValueError("时基和时域无效")

    @property
    def seconds(self):
        return Fraction(self.ticks * self.num, self.den)

    @classmethod
    def from_frames(cls, index, rate, *, domain="project"):
        """帧率可传入 Fraction(30000, 1001)。"""
        rate = rational(rate)
        return cls(index, rate.denominator, rate.numerator, domain)

    def frame_at(self, rate):
        """返回包含该时刻的帧号或样本序号，向负无穷取整。"""
        rate = rational(rate)
        if rate <= 0:
            raise ValueError("频率须大于零")
        return floor(self.seconds * rate)


@dataclass(frozen=True, slots=True)
class MediaSpan:
    """同一时域下的左闭右开区间，允许空区间。"""

    start: MediaTime
    end: MediaTime

    def __post_init__(self):
        if self.start.domain != self.end.domain or self.start.seconds > self.end.seconds:
            raise ValueError("时间域不同或区间逆序")

    def __contains__(self, value):
        return (self.start.domain == value.domain
                and self.start.seconds <= value.seconds < self.end.seconds)

    @property
    def duration(self):
        return self.end.seconds - self.start.seconds

@dataclass(frozen=True, slots=True)
class MediaWindow:
    """可见时间窗，单位为秒。所有缩放和平移保留精确分数。"""

    start: Fraction
    end: Fraction

    def __post_init__(self):
        object.__setattr__(self, "start", rational(self.start))
        object.__setattr__(self, "end", rational(self.end))
        if self.end <= self.start:
            raise ValueError("时间窗必须有正跨度")

    @property
    def duration(self):
        return self.end - self.start

    def at(self, offset, width):
        """从逻辑像素反算时间。窗口之外的拖动可外推。"""
        if width <= 0:
            raise ValueError("视图宽度无效")
        return self.start + rational(offset) * self.duration / rational(width)

    def x(self, seconds, width):
        return (rational(seconds) - self.start) * rational(width) / self.duration

    def zoom(self, factor, offset, width):
        factor = rational(factor)
        if factor <= 0:
            raise ValueError("缩放倍率无效")
        t = self.at(offset, width)
        return MediaWindow(t + (self.start - t) / factor, t + (self.end - t) / factor)

    def moved(self, delta):
        return MediaWindow(self.start + rational(delta), self.end + rational(delta))

    def bounded(self, bounds):
        if not bounds:
            return self
        if self.duration >= bounds.duration:
            return bounds
        return self.moved(max(bounds.start - self.start, min(0, bounds.end - self.end)))


@dataclass(frozen=True, slots=True)
class TimeSegment:
    """一段项目时间到源秒数的线性映射。负速对应倒播，零速保持首个源时刻。"""

    window: MediaWindow
    source_start: Fraction
    speed: Fraction = Fraction(1)

    def __post_init__(self):
        object.__setattr__(self, "source_start", rational(self.source_start))
        object.__setattr__(self, "speed", rational(self.speed))

    def source_at(self, time):
        time = rational(time)
        if self.window.start <= time < self.window.end:
            return self.source_start + (time - self.window.start) * self.speed
        return None

    def project_at(self, source):
        source = rational(source)
        if self.speed == 0:
            return self.window if source == self.source_start else None
        time = self.window.start + (source - self.source_start) / self.speed
        return time if self.window.start <= time < self.window.end else None


@dataclass(frozen=True, slots=True)
class FrameClock:
    """时码与可选的变帧率 PTS 索引。offset 和 drop_frame 只修改显示编号。"""

    rate: Fraction
    pts: tuple = ()
    offset: int = 0
    drop_frame: bool = False

    def __post_init__(self):
        rate = rational(self.rate)
        if rate <= 0:
            raise ValueError("帧率须为正数")
        if type(self.offset) is not int or type(self.drop_frame) is not bool:
            raise ValueError("时码偏移必须为整数帧，跳号开关必须为布尔值")
        if self.drop_frame and rate*1001 not in (30000, 60000, 120000):
            raise ValueError("跳号时码需要支持该计数规则的精确有理帧率")
        object.__setattr__(self, "rate", rate)
        pts = tuple(map(rational, self.pts))
        if any(a >= b for a, b in zip(pts, pts[1:])):
            raise ValueError("呈现时间戳必须严格递增")
        object.__setattr__(self, "pts", pts)

    def at(self, frame):
        if self.pts:
            if not (0 <= frame < len(self.pts)):
                raise IndexError("帧号超出时间戳表范围")
            return self.pts[frame]
        return rational(frame) / self.rate

    def frame_at(self, seconds):
        from bisect import bisect_right

        seconds = rational(seconds)
        if self.pts:
            return bisect_right(self.pts, seconds) - 1
        return floor(seconds * self.rate)

    def timecode(self, frame):
        """负帧、长于一天的项目和三位帧编号均保留，不对 24 小时取模。"""
        nominal = max(1, round(self.rate))
        frame += self.offset
        number = abs(frame)
        if self.drop_frame:
            # 每十分钟的第一分钟不跳号，其余九分钟跳过最前面的编号。始终按整数帧计算。
            minute = nominal*60
            skip = nominal//15
            blocks, inside = divmod(number, 10*minute-9*skip)
            omitted = 9*blocks
            if inside >= minute:
                omitted += 1+(inside-minute)//(minute-skip)
            number += omitted*skip
        seconds, index = divmod(number, nominal)
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        digits = max(2, len(str(nominal - 1)))
        sign = "-" if frame < 0 else ""
        separator = ";" if self.drop_frame else ":"
        return f"{sign}{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{index:0{digits}d}"


@dataclass(frozen=True, slots=True)
class MediaCommand:
    """宿主请求。请求号在同一发送者中单调增加，按时钟代次和控制域确认。"""

    kind: str
    value: object
    request_id: int
    epoch: int
    domain: str
    sender_id: str = ""
    playback_id: str = ""


class CommandQueue:
    """各控制域只保留一条末次意图，避免陈旧到达的操作改变界面。"""

    def __init__(self):
        self.epoch = self.serial = 0
        self.sender_id = self.playback_id = uuid4().hex
        self.pending = {}

    def reset(self, epoch, playback_id=None):
        if playback_id is not None:
            if not isinstance(playback_id, str) or not playback_id.strip():
                raise ValueError("播放域标识须为非空字符串")
            self.playback_id = playback_id
        self.epoch = epoch
        self.pending.clear()

    def request(self, kind, value=None, *, domain=None):
        self.serial += 1
        cmd = MediaCommand(kind, value, self.serial, self.epoch, domain or kind,
                           self.sender_id, self.playback_id)
        self.pending[cmd.domain] = cmd
        return cmd

    def accept(self, cmd):
        if not isinstance(cmd, MediaCommand) or self.pending.get(cmd.domain) != cmd:
            return False
        del self.pending[cmd.domain]
        return True
