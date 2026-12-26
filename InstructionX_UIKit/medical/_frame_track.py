# -*- coding: utf-8 -*-
"""独立的源帧时基与间隙索引。以真实编号和时间段定位，不为空位生成影像。"""

from bisect import bisect_right
from dataclasses import dataclass

from .models import DocumentRef
from .source import MedicalError


@dataclass(frozen=True, slots=True)
class FramePoint:
    """一帧的不可变源引用与显示范围，时间和持续长度均用纳秒。"""

    ref: DocumentRef
    number: int
    timestamp_ns: int | None = None
    duration_ns: int | None = None

    def __post_init__(self):
        if (not isinstance(self.ref, DocumentRef) or type(self.number) is not int or self.number < 0
                or self.timestamp_ns is not None and type(self.timestamp_ns) is not int
                or self.duration_ns is not None and (type(self.duration_ns) is not int or self.duration_ns <= 0)):
            raise MedicalError("timeline.point")


class FrameTrack:
    """不展开稀疏帧号。没有完整时基时整条轨道只使用帧号。"""

    def __init__(self, points):
        points = tuple(points)
        if not points or not all(isinstance(p, FramePoint) for p in points):
            raise MedicalError("timeline.empty")
        if any(p.ref.token != points[0].ref.token for p in points):
            raise MedicalError("timeline.source")
        self.points = points
        self.numbers = tuple(p.number for p in points)
        if any(a >= b for a, b in zip(self.numbers, self.numbers[1:])):
            raise MedicalError("timeline.order")
        self.by_ref = {p.ref: p for p in points}
        if len(self.by_ref) != len(points):
            raise MedicalError("timeline.duplicate")
        self.timed = all(p.timestamp_ns is not None for p in points) and (
            len(points) > 1 or points[0].duration_ns is not None)
        self.origin = points[0].timestamp_ns if self.timed else points[0].number
        self.starts = tuple((p.timestamp_ns if self.timed else p.number)-self.origin for p in points)
        ends, gaps = [], []
        interval = None
        for i, p in enumerate(points):
            start = self.starts[i]
            has_next = i+1 < len(points)
            if has_next:
                ahead = self.starts[i+1]
                count = self.numbers[i+1]-p.number
                if ahead < start+count:
                    raise MedicalError("timeline.order")
                interval = (ahead-start)//count
            length = (p.duration_ns or interval) if self.timed else 1
            stop = start+length
            if has_next:
                if stop > ahead or ahead-stop < count-1:
                    raise MedicalError("timeline.overlap")
                if stop < ahead:
                    gaps.append((stop, ahead, p.number+1, self.numbers[i+1]-1))
            ends.append(stop)
        self.ends = tuple(ends)
        self.extent = ends[-1]
        self.gaps = tuple(gaps)

    def at(self, offset):
        index = bisect_right(self.starts, offset)-1
        return index if index >= 0 and offset < self.ends[index] else None

    def find(self, number):
        index = bisect_right(self.numbers, number)-1
        return index if index >= 0 and self.numbers[index] == number else None

    def position(self, number):
        i = bisect_right(self.numbers, number)-1
        if i < 0 or number > self.numbers[-1]:
            raise MedicalError("timeline.range")
        if self.numbers[i] == number:
            return self.starts[i]
        return self.ends[i]+((number-self.numbers[i]-1)*(self.starts[i+1]-self.ends[i])//
                             (self.numbers[i+1]-self.numbers[i]-1))

    def number_at(self, offset):
        i = bisect_right(self.starts, offset)-1
        if not 0 <= offset < self.extent:
            raise MedicalError("timeline.range")
        if offset < self.ends[i]:
            return self.numbers[i]
        count = self.numbers[i+1]-self.numbers[i]-1
        if not count:
            return None
        gap = self.starts[i+1]-self.ends[i]
        return self.numbers[i]+1+((offset-self.ends[i]+1)*count-1)//gap
