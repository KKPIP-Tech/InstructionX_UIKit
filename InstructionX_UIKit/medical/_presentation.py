# -*- coding: utf-8 -*-
"""GSPS 显示区的像素中心、旋转及两类锚点。无测量或标定推断。"""

from math import isfinite

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF, QTransform

from ._render.controls import box
from ._render.graphic import path
from ._render.view import clipped, ink, label, pen
from .source import MedicalError


def _curve(points):
    out = QPolygonF()
    for i in range(len(points)-1):
        a, b = points[max(0, i-1)], points[i]
        c, d = points[i+1], points[min(i+2, len(points)-1)]
        for j in range(12):
            t = j/12
            out.append(b + (c-a + (a*2-b*5+c*4-d+(b*3-a-c*3+d)*t)*t)*(.5*t))
    out.append(points[-1])
    return out


class Presentation:
    def __init__(self, view, state, pixels_per_mm):
        state.validate(view.frame)
        if state.mode == "TRUE SIZE" and (not isinstance(pixels_per_mm, (int, float))
                                          or not isfinite(pixels_per_mm) or pixels_per_mm <= 0):
            raise MedicalError("gsps.calibration")
        self.state = state
        self.physical_scale = pixels_per_mm
        self.screen = view.screen()
        self.dpr = view.devicePixelRatioF()

    def geometry(self, view):
        s = self.state
        x1, y1, x2, y2 = s.area
        sx, sy = s.aspect[::-1]
        w, h = (abs(x2-x1)+1)*sx, (abs(y2-y1)+1)*sy
        if s.rotation in (90, 270):
            w, h = h, w
        r = view.image_rect()
        ratio = min(max(1, r.width())/w, max(1, r.height())/h)
        if s.mode == "MAGNIFY":
            ratio = s.magnification/min(sx, sy)/view.devicePixelRatioF()
        elif s.mode == "TRUE SIZE":
            ratio = self.physical_scale/view.devicePixelRatioF()
        rect = QRectF(0., 0., w*ratio, h*ratio)
        rect.moveCenter(r.center())
        center = rect.center()+view._offset
        t = QTransform().translate(center.x(), center.y())
        t.scale(-1 if view._flip[0] else 1, -1 if view._flip[1] else 1)
        t.rotate(view._rotate)
        t.scale(sx*ratio*view._zoom, sy*ratio*view._zoom)
        t.translate(1-(x1+x2)*.5, 1-(y1+y2)*.5)
        return t, rect

    @staticmethod
    def _point(t, rect, units, x, y):
        if units == "PIXEL":
            return t.map(QPointF(x-.5, y-.5))
        return QPointF(rect.x()+x*rect.width(), rect.y()+y*rect.height())

    def project(self, view, units, point):
        if units not in ("PIXEL", "DISPLAY"):
            raise ValueError("gsps.units")
        return self._point(*self.geometry(view), units, *point)

    def paint(self, view, p):
        t, rect = self.geometry(view)
        with clipped(p, rect):
            for g in self.state.graphics:
                def project(x, y):
                    return self._point(t, rect, g.units, x, y)
                if g.kind == "TEXT":
                    anchor = project(*g.points[0]) if g.points else None
                    if g.bounds:
                        corners = (self._point(t, rect, g.box_units, *pt) for pt in g.bounds)
                        target = QRectF(*corners).normalized()
                    else:
                        target = QRectF(anchor.x()+6, anchor.y()-23,
                                        min(220, max(24, 10*len(g.text)+12)), 24)
                        if target.right() > rect.right():
                            target.moveRight(anchor.x()-6)
                        if target.top() < rect.top():
                            target.moveTop(anchor.y()+6)
                    if anchor is not None and g.leader:
                        x = max(target.left(), min(target.right(), anchor.x()))
                        y = max(target.top(), min(target.bottom(), anchor.y()))
                        p.setPen(pen("medical.amber", 1.3))
                        p.drawLine(anchor, QPointF(x, y))
                        p.setBrush(ink("medical.amber"))
                        p.drawEllipse(QRectF(anchor.x()-2, anchor.y()-2, 4, 4))
                    box(p, target, "medical.scope", alpha=.88)
                    align = {"LEFT": Qt.AlignLeft, "RIGHT": Qt.AlignRight,
                             "CENTER": Qt.AlignHCenter}[g.align]
                    lines = g.text.splitlines() or [""]
                    step = min(22, target.height()/len(lines))
                    for i, line in enumerate(lines):
                        row = QRectF(target.x()+4, target.y()+i*step, target.width()-8, step)
                        label(p, row, line, "medical.bright", "sm", align=align | Qt.AlignVCenter)
                    continue
                points = path(g.kind, g.points, project)
                p.setPen(pen("medical.amber", 1.6))
                p.setBrush(ink("medical.amber", .25) if g.filled else Qt.NoBrush)
                if g.kind == "POINT":
                    pos = points[0]
                    p.drawEllipse(QRectF(pos.x()-3, pos.y()-3, 6, 6))
                else:
                    if g.kind == "INTERPOLATED":
                        points = _curve(points)
                    (p.drawPolygon if g.filled else p.drawPolyline)(points)
