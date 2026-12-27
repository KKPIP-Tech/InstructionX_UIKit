# -*- coding: utf-8 -*-
"""有界量尺。针位只在显示区间截断，配套读数仍显示原值。"""

from PySide6.QtCore import QPointF, QRectF, Qt

from .drawing import arc, disc, ink, marker, pen, polar, ticks


def fraction(value, low, high):
    return max(0., min(1., (value-low)/(high-low)))


def rail(p, bar, value, low, high, *, bands=(), limit=None, role="instrument.actual", filled=False):
    """水平量尺，区间端点和指示值必须已处于同一量纲。"""
    def position(v):
        return bar.x()+fraction(v, low, high)*bar.width()
    p.fillRect(bar, ink("border.strong"))
    for band in bands:
        a, b = position(band["low"]), position(band["high"])
        if b > a:
            p.fillRect(QRectF(a, bar.top(), b-a, bar.height()), ink(band.get("role", "instrument.actual")))
            p.setPen(pen("text.primary"))
            for x in (a, b):
                p.drawLine(QPointF(x, bar.top()-3), QPointF(x, bar.bottom()+3))
    if value is not None:
        x = position(value)
        if filled:
            p.fillRect(QRectF(bar.x(), bar.y(), x-bar.x(), bar.height()), ink(role))
        else:
            marker(p, QPointF(x, bar.y()-2), 0, 0, 5, role=role)
    if limit is not None and low <= limit <= high:
        x = position(limit)
        p.setPen(pen("instrument.draft", 2))
        p.drawLine(QPointF(x, bar.top()-6), QPointF(x, bar.bottom()+6))


def gauge(p, center, r, value, low, high, *, limit=None, start=-104, sweep=208,
          count=20, major=5, role="instrument.actual", needle=False, zone=False, tick_fraction=1.):
    """圆弧分度表。跨度、刻度和限值来自本次绘制的配置。"""
    if r < 12:
        return
    def bearing(v):
        return start+sweep*fraction(v, low, high)
    if needle:
        p.setPen(pen("border.strong"))
        p.setBrush(ink("bg.muted"))
        p.drawEllipse(disc(center, r+6))
    arc(p, center, r, start, sweep, "border.strong", 3 if needle else 6)
    if value is not None:
        angle = bearing(value)
        if needle:
            p.setPen(pen(role, 2.5))
            p.drawLine(polar(center, -r*.1, angle), polar(center, r*.84, angle))
            p.setBrush(ink(role))
            p.drawEllipse(center, 3, 3)
        elif angle > start:
            arc(p, center, r, start, angle-start, role, 6)
    ticks(p, center, r-5, start, sweep*tick_fraction, count, major, length=min(10, r*.14), minor=r > 57)
    if limit is not None and low <= limit <= high:
        angle = bearing(limit)
        if zone and limit < high:
            arc(p, center, r+2, angle, start+sweep-angle, "danger", 4)
        p.setPen(pen("instrument.draft", 3))
        p.drawLine(polar(center, r-10, angle), polar(center, r+4, angle))
