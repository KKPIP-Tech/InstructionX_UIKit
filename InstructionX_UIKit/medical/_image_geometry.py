# -*- coding: utf-8 -*-
"""从零基像素中心到逻辑视口的往返以及角标和比例尺。"""

from math import floor, log10

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QTransform

from ._render.controls import box
from ._render.view import label, pen
from ._wave_scene import line


def spacing(geometry):
    if not geometry.calibrated:
        return 1., 1.
    sx, sy = np.linalg.norm(geometry.affine[:3, :2], axis=0)
    return float(sx), float(sy)


def transform(rect, shape, scale, zoom, pan, angle, flip):
    h, w = shape[:2]
    sx, sy = scale
    bounds = QTransform().rotate(angle).mapRect(QRectF(0, 0, w*sx, h*sy))
    ratio = min(max(1, rect.width())/bounds.width(), max(1, rect.height())/bounds.height())
    center = rect.center() + pan
    t = QTransform().translate(center.x(), center.y())
    t.scale(-1 if flip[0] else 1, -1 if flip[1] else 1)
    t.rotate(angle)
    t.scale(sx*zoom*ratio, sy*zoom*ratio)
    t.translate((1-w)/2, (1-h)/2)
    return t


def texcoords(t, shape, widget):
    inv, ok = t.inverted()
    if not ok:
        raise ValueError("image.transform")
    h, w = shape[:2]
    start = inv.map(QPointF())
    x = inv.map(QPointF(widget.width(), 0))-start
    y = inv.map(QPointF(0, widget.height()))-start
    return (((start.x()+.5)/w, (start.y()+.5)/h, .5),
            (x.x()/w, x.y()/h, 0.), (y.x()/w, y.y()/h, 0.))


def orientation(geometry, t, text):
    if not geometry.calibrated:
        return (), None
    inv, ok = t.inverted()
    if not ok:
        return (), None
    matrix = geometry.affine[:3, :2] @ np.array([[inv.m11(), inv.m21()], [inv.m12(), inv.m22()]])
    length = float(np.linalg.norm(matrix[:, 0]))
    if geometry.space not in ("LPS", "RAS"):
        return (), length
    if geometry.space == "RAS":
        matrix[:2, :] *= -1
    names = (("rightLetter", "leftLetter"), ("anteriorLetter", "posteriorLetter"),
             ("footLetter", "headLetter"))

    def mark(v):
        order = np.argsort(-np.abs(v), kind="stable")
        limit = .1*np.linalg.norm(v)
        return "".join(text(names[i][int(v[i] > 0)]) for i in order if abs(v[i]) > limit)

    x, y = matrix.T
    return tuple(map(mark, (-x, x, -y, y))), length


def ruler_size(length, target, fixed=None):
    if length is None or length <= 0:
        return None
    size = length*max(1, target)
    step = 10.**floor(log10(size))
    value = fixed or min((step*n for n in (1, 2, 5, 10)), key=lambda n: abs(n-size))
    return value, value/length


def draw_compass(p, rect, state, unit, *, badges=False, show=(True, True), fixed=None):
    marks, length = state
    mid = rect.center()
    if marks and show[0] and rect.width() >= 90 and rect.height() >= 90:
        centers = ((rect.left()+20, mid.y()), (rect.right()-20, mid.y()),
                   (mid.x(), rect.top()+18), (mid.x(), rect.bottom()-18))
        for i, (key, pt) in enumerate(zip(marks, centers)):
            r = QRectF(0, 0, 36, 24)
            r.moveCenter(QPointF(*pt))
            if badges:
                box(p, r, "medical.bar", radius=4)
            label(p, r, key, "medical.mint" if badges and i < 2 else "medical.caption",
                  "sm", weight="semibold")
    if length and show[1] and rect.width() >= 180 and rect.height() >= 122:
        size, width = ruler_size(length, min(94, rect.width()*.19), fixed)
        if width > rect.width()*.46:
            return
        x, y = rect.left()+16, rect.bottom()-20
        role = "medical.amber" if badges else "medical.bright"
        p.setPen(pen(role, 1.1))
        line(p, x, y, x+width, y)
        for i in range(11):
            a = x+width*i/10
            line(p, a, y, a, y-(9 if i%5 == 0 else 5))
        label(p, QRectF(x, y-29, max(56, width), 20), f"{size:g} {unit}", role, "xs")
