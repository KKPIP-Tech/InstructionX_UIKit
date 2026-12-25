# -*- coding: utf-8 -*-
"""供电、油路和机舱系统的只读状态符号。只呈现外部开关与反馈。"""

from PySide6.QtCore import QPointF, QRectF, Qt

from ..theme import T
from .drawing import disc, ink, label, marker, pen


def connection(p, start, end, active, selected=False):
    """连接关系与实际流动分离。仅显式正反馈显示箭头。"""
    role = "instrument.actual" if active is True else "instrument.grid"
    if selected:
        p.setPen(pen("instrument.selected", 7, opacity=.22))
        p.drawLine(start, end)
    p.setPen(pen(role, 2.5 if active is True else 1.5, dashed=active is None))
    p.drawLine(start, end)
    if active is True:
        angle = 0 if end.y() > start.y() else 180
        if abs(end.x()-start.x()) > abs(end.y()-start.y()):
            angle = 270 if end.x() > start.x() else 90
        marker(p, end, angle, 0, 5, role=role)


def valve(p, point, state, size=10):
    """沿横向管道的已开、已闭和未知阀位。"""
    role = "instrument.actual" if state is True else "instrument.draft"
    p.setPen(pen(role, 2))
    p.setBrush(ink("bg.base"))
    p.drawEllipse(disc(point, size))
    if state is not None:
        d = QPointF(size-2, 0) if state else QPointF(0, size-2)
        p.drawLine(point-d, point+d)
    else:
        label(p, disc(point, size), "?", role, "sm", weight="medium")


def tank(p, box, fraction, role="instrument.actual"):
    """竖直容量条。未标定时保留断续边框，不填充假液位。"""
    p.setBrush(ink("bg.muted"))
    p.setPen(pen("instrument.grid", 1, dashed=fraction is None))
    p.drawRoundedRect(box, T("radius.sm"), T("radius.sm"))
    if fraction is not None:
        inner = box.adjusted(2, 2, -2, -2)
        amount = max(0., min(1., fraction))*inner.height()
        p.fillRect(QRectF(inner.x(), inner.bottom()-amount, inner.width(), amount), ink(role))


def breaker(p, a, b, state, role):
    """开关反馈。未知时保留断口，禁止画实线连接。"""
    p.setPen(pen(role, 2))
    p.setBrush(ink("bg.base"))
    for pt in (a, b):
        p.drawEllipse(disc(pt, 3))
    if state is None:
        label(p, disc((a+b)*.5, 10), "?", "text.secondary", "sm")
    else:
        dx, dy = b.x()-a.x(), b.y()-a.y()
        p.drawLine(a, b if state else a+QPointF(.78*dx+.56*dy, .78*dy-.56*dx))
