# -*- coding: utf-8 -*-
"""砖形图。宿主可交付已计算的砖，也可从价格源确定性回放。"""

from decimal import Decimal
from math import isfinite
from numbers import Integral

import numpy as np
from PySide6.QtCore import QRectF

from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, rectangle


def renko_bricks(prices, *, size=1., reversal=2, reference=None, source="close",
                 include_partial=False, max_bricks=1_000_000):
    """由首价或 reference 锚定网格。反转跨过 reversal-1 格，跳价的每砖均指向原行。"""
    if not isfinite(size) or size <= 0:
        raise ValueError("brickSize 必须为正数")
    if not isinstance(reversal, Integral) or reversal < 1:
        raise ValueError("reversal 必须为正整数")
    if not isinstance(max_bricks, Integral) or max_bricks < 1:
        raise ValueError("maxBricks 必须为正整数")
    if reference is not None and not isfinite(reference):
        raise ValueError("reference 必须为有限值")
    step = Decimal(str(size))
    last = None if reference is None else Decimal(str(reference))
    result, direction, tail = [], 0, None
    for i, item in enumerate(rows(prices)):
        time, price = i, item
        if isinstance(item, dict):
            price = item.get(source, item.get("value"))
            time = item.get("time", i)
        elif isinstance(item, (tuple, list, np.ndarray)):
            time, price = item
        if price is None or not isfinite(price):
            continue
        current = Decimal(str(price))
        if last is None:
            last = current
            continue
        sign = 1 if current > last else -1
        skip = int(reversal-1) if sign == -direction else 0
        count = int(abs(current-last)//step)-skip
        meta = dict(sourceIndex=i, time=time, price=float(price))
        if count > max_bricks-len(result):
            raise ValueError(f"data[{i}] 产生的砖数超过 maxBricks")
        if count > 0:
            last += sign*step*skip
            for _ in range(count):
                end = last + sign*step
                result.append(dict(open=float(last), close=float(end), complete=True, **meta))
                last = end
            direction = sign
        tail = (dict(open=float(last), close=float(current), complete=False, **meta)
                if include_partial and current != last else None)
    if tail is not None:
        if len(result) >= max_bricks:
            raise ValueError("未完成砖超过 maxBricks")
        result.append(tail)
    return result


def _bricks(opt):
    if opt.get("input", "bricks") == "prices":
        return renko_bricks(opt.get("data", []), size=opt.get("brickSize", 1.),
                            reversal=opt.get("reversal", 2), reference=opt.get("reference"),
                            source=opt.get("priceSource", "close"),
                            include_partial=opt.get("includePartial", False),
                            max_bricks=opt.get("maxBricks", 1_000_000))
    if opt.get("input", "bricks") != "bricks":
        raise ValueError("input 需要 bricks 或 prices")
    data = rows(opt.get("data", []))
    bricks = []
    for i, item in enumerate(data):
        if not isinstance(item, dict) or not all(k in item and isfinite(item[k]) for k in ("open", "close")):
            raise ValueError(f"data[{i}] 需要 open、close")
        if not item.get("complete", True) and i != len(data)-1:
            raise ValueError(f"data[{i}] 只有末砖可未完成")
        if not isinstance(item.get("sourceIndex", i), Integral) or item.get("sourceIndex", i) < 0:
            raise ValueError(f"data[{i}].sourceIndex 无效")
        bricks.append(item)
    return bricks


@builtin("renko")
class Renko(Layer):
    @staticmethod
    def validate(opt, option):
        _bricks(opt)
        if not 0 < opt.get("brickWidth", .86) <= 1:
            raise ValueError("brickWidth 需在 (0, 1] 内")

    @staticmethod
    def bounds(opt):
        bs = _bricks(opt)
        if not bs:
            return []
        return [[-.5, min(min(b["open"], b["close"]) for b in bs)],
                [len(bs)-.5, max(max(b["open"], b["close"]) for b in bs)]]

    @staticmethod
    def category_count(opt):
        return len(_bricks(opt))

    def build(self, geom):
        self.bricks = _bricks(self.opt)
        c = self._coord
        pitch = abs(c.map_point(1, 0).x()-c.map_point(0, 0).x())
        width = max(.5, pitch*self.opt.get("brickWidth", .86))
        palette = self.chart.palette()
        for i, brick in enumerate(self.bricks):
            start, end = brick["open"], brick["close"]
            a, b = c.map_point(i, start), c.map_point(i, end)
            if a.x()+width < geom.plot.left() or a.x()-width > geom.plot.right():
                continue
            rect = QRectF(a.x()-width/2, min(a.y(), b.y()), width, max(1., abs(a.y()-b.y())))
            up = end >= start
            color = ink(self.opt.get("upColor" if up else "downColor"), palette[0 if up else 1])
            complete = bool(brick.get("complete", True))
            geom.box(rect, ink(color, opacity=.85 if complete else .22), color)
            idx = brick.get("sourceIndex", i)
            self.hit(rectangle(rect), idx if self.opt.get("input") == "prices" else i,
                     [start, end], rect.center(), brickIndex=i, complete=complete, color=color,
                     **({} if self.opt.get("input") == "prices" or "sourceIndex" not in brick
                        else {"sourceIndex": idx}),
                     time=brick.get("time", idx), rawValue=brick.get("price", end))

    @staticmethod
    def tooltip_value(info):
        from .readout import render
        when, price = (render(info[key], {"_source": True, "_significant": 8}) for key in ("time","rawValue"))
        return f"{when}   {info['value'][0]:g} → {info['value'][1]:g}   ({price})"
