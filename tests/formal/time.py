# -*- coding: utf-8 -*-
"""直接传入精确分数，逐项检查带符号时刻、窗外锚点及停帧的多值逆映射。"""

from fractions import Fraction

from InstructionX_UIKit.media.timing import FrameClock, MediaSpan, MediaTime, MediaWindow, TimeSegment
from tests.formal.protocol import Scenario


def encode(n):
    return 2 * n if n >= 0 else -2 * n - 1


def signed(n):
    return -(n//2) - 1 if n % 2 else n//2


def pair(value):
    assert isinstance(value, Fraction)
    return [encode(value.numerator), value.denominator]


def samples():
    yield Scenario("跨过零点与亚帧", [[0, encode(t), 30000, 30000, 1001]
                               for t in (-1002, -1001, -1000, -1, 0, 1, 1000, 1001, 1002)])
    for frame in (-(10**16), -1, 0, 10**16):
        yield Scenario(f"项目原点 {frame}，窗外及分数像素锚点",
                       [[1, encode(frame), 41, 60000, 1001, 3840, encode(x), d, 11, 4]
                        for x, d in ((-7, 4), (0, 1), (3840, 7), (3840, 1), (3850, 1))])
    for v in (-3, 0, 1):
        yield Scenario(f"变速 {v}/2 前后边界",
                       [[2, encode(-71), 13, encode(v), 2, encode(t)] for t in (-1, 0, 1, 12, 13, 14)])
    yield Scenario("允许空区间，末端不包含", [[3, n, encode(t)] for n in (0, 8) for t in (-1, 0, 7, 8)])


def observe(events):
    rows = []
    for row in events:
        match row:
            case [0, num, den, f, g]:
                rate = Fraction(f, g)
                point = MediaTime(signed(num), 1, den)
                frame = point.frame_at(rate)
                clock = FrameClock(rate)
                assert frame == clock.frame_at(point.seconds)
                assert clock.at(frame) <= point.seconds < clock.at(frame+1)
                assert MediaTime.from_frames(frame, rate).seconds == clock.at(frame)
                rows.append([0, encode(frame)])
            case [1, j, n, f, g, width, x, y, p, q]:
                start, rate = signed(j), Fraction(f, g)
                px, k = Fraction(signed(x), y), Fraction(p, q)
                win = MediaWindow(start / rate, (start+n) / rate)
                anchor = win.at(px, width)
                zoomed = win.zoom(k, px, width)
                assert zoomed.zoom(1/k, px, width) == win
                assert zoomed.at(px, width) == anchor
                rows.append([1, *pair(anchor), *pair(win.x(anchor, width)), *pair(zoomed.start),
                             *pair(zoomed.end), *pair(zoomed.at(px, width))])
            case [2, j, n, v, d, offset]:
                win = MediaWindow(signed(j), signed(j)+n)
                segment = TimeSegment(win, 84, Fraction(signed(v), d))
                point = win.start + signed(offset)
                mapped = segment.source_at(point)
                if mapped is None:
                    assert point < win.start or point >= win.end
                    rows.append([2, 0])
                else:
                    back = segment.project_at(mapped)
                    if isinstance(back, MediaWindow):
                        assert back == win and v == 0 and segment.project_at(mapped+1) is None
                        rows.append([2, 1, *pair(mapped), 1])
                    else:
                        assert back == point and v
                        rows.append([2, 1, *pair(mapped), 0, *pair(back)])
            case [3, n, t]:
                span = MediaSpan(MediaTime(0), MediaTime(n))
                assert MediaTime(signed(t), domain="source") not in span
                rows.append([3, int(MediaTime(signed(t)) in span)])
            case _:
                raise ValueError(f"未知时间查询 {row}")
    return rows


def violation(observed):
    for row in observed:
        if row[0] == 1:
            assert row[1:3] == row[-2:]
    return ""
