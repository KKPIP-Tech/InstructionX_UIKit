# -*- coding: utf-8 -*-
"""媒体时钟的有理数运算。项目、源和采样时刻仅由宿主显式映射。"""

from dataclasses import dataclass
from fractions import Fraction
from math import floor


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
