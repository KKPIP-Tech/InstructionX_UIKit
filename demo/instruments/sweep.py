# -*- coding: utf-8 -*-
"""手册的模拟雷达发射机与扫线。扫线独立于强度矩阵，不能成为量测目标。"""

from math import cos, sin

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit._draw import arc_points
from InstructionX_UIKit.components import EchoFrame
from InstructionX_UIKit.theme import T

from .motion import change


def _weather(base):
    """两个切片保有各自的覆盖范围。门值来自缓慢漂移的模拟降水。"""
    cells = base["intensity"]
    rows, cols = cells.shape
    angles, gates = np.arange(rows)[:, None], np.arange(cols)[None, :]
    y, x = np.mgrid[-15:18:73j, 0:80:104j]
    vertical = EchoFrame(scan_id="V · 73 × 104", sector=(-15, 18), range=80, tilt=1.5,
                         mode="WX", gain="AUTO", valid=np.ones_like(x, dtype=bool))

    def generate(t):
        shift = round(10*sin(.47*t))
        distances = np.rint(gates+8*sin(.51*t)+3*np.sin(angles*.08+t)).astype(int)
        bearings = angles+shift
        inside = (distances >= 0) & (distances < cols) & (bearings >= 0) & (bearings < rows)
        texture = cells[bearings.clip(0, rows-1), distances.clip(0, cols-1)]
        texture[~inside] = 0
        field = np.exp(-((y-3*sin(.53*t))/8)**2-((x-44+6*sin(.51*t))/13)**2)
        field += .76*np.exp(-((y+5)/5)**2-((x-65-6*cos(.44*t))/7)**2)
        profile = np.clip(field*4.2, 0, 4).astype(np.uint8)
        return change(base, intensity=texture), change(vertical, intensity=profile)

    return generate


def _marine(base):
    """船首转动时岸线维持真方位，两片离散回波在近场缓慢移动。"""
    cells = base["intensity"]
    rows, cols = cells.shape

    def generate(t):
        turn = 8*sin(.53*t)
        heading = base["heading"]+turn
        image = np.roll(cells, -round(turn*rows/360), axis=0)
        for azimuth, distance in ((52+7*sin(.68*t), 2.1+.42*cos(.48*t)),
                                  (318+9*cos(.42*t), 1.4+.55*sin(.46*t))):
            row = round((azimuth-heading)*rows/360)
            col = round(distance*cols/base["range"])
            image[np.arange(row-6, row+7) % rows, col-2:col+3] = 2
            image[np.arange(row-3, row+4) % rows, col-1:col+2] = 3
        return change(base, intensity=image, heading=round(heading, 2))

    return generate


def source(code, base):
    return (_weather if code == "R01" else _marine)(base), 16


class Sweep(QWidget):
    """只在手册中标注当前扫描方向。沿雷达原有坐标投影，不拦截量测和切片操作。"""

    def __init__(self, view):
        super().__init__(view)
        self.seconds = 0.
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.hide()
        view.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def advance(self, seconds):
        self.seconds = seconds
        if self.isHidden():
            self.setGeometry(self.parentWidget().rect())
            self.show()
            self.raise_()
        self.update()

    def paintEvent(self, event):
        view = self.parentWidget()
        axis = view._axis()
        if axis is None or view._details or view.scan_state() not in ("echo", "no_echo"):
            return
        if axis.full:
            angle = view._echo_axis(axis).angle+self.seconds*96
            trail = 36
        else:
            phase = self.seconds*1.25
            offset = (axis.stop+axis.start+(axis.stop-axis.start)*sin(phase))*.5
            angle = axis.angle+(-offset if axis.vertical else offset)
            past = min(14, offset-axis.start) if cos(phase) >= 0 else -min(14, axis.stop-offset)
            trail = -past if axis.vertical else past
        c, r = axis.center, axis.radius
        circle = QRectF(c.x()-r, c.y()-r, 2*r, 2*r)
        points = arc_points(circle, 90-angle, trail)
        accent = QColor(T("color.instrument.actual"))
        gradient = QConicalGradient(c, (90-angle) % 360)
        tint = QColor(accent)
        tint.setAlphaF(.21)
        clear = QColor(accent)
        clear.setAlpha(0)
        origin = 0 if trail >= 0 else 1
        gradient.setColorAt(origin, tint)
        gradient.setColorAt(origin+trail/360, clear)
        gradient.setColorAt(1-origin, clear)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setClipRect(view._areas()[1])
            p.setPen(Qt.NoPen)
            p.setBrush(gradient)
            p.drawPolygon(QPolygonF([c]+[QPointF(x, y) for x, y in points]))
            accent.setAlphaF(.85)
            p.setPen(QPen(accent, 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(c, QPointF(*points[0]))
