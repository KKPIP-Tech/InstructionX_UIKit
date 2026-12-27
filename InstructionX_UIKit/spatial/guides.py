# -*- coding: utf-8 -*-
"""空间标尺、米制地面网格和正交方向方片，随主题和视角更新。"""

from math import ceil, floor, log10
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPolygonF

from .._instruments.drawing import ink, label, pen


def nice_step(pixels, scale):
    raw = pixels/scale
    decade = 10.**floor(log10(raw))
    return next(i*decade for i in (1., 2., 5., 10.) if i*decade >= raw)


def grid(camera, ground):
    """只生成屏内相交的网格线，极低仰角时合并重叠线段。"""
    corners = [camera.ground(x, y, ground) for x in (0., camera.width) for y in (0., camera.height)]
    if corners[0] is None:
        return None
    low = np.min(corners, axis=0)
    high = np.max(corners, axis=0)
    step = nice_step(26./max(.1, abs(camera.basis[2][2])**.5), camera.scale)
    if max(high-low)/step > 512:
        step = nice_step(max(high-low)/256, 1.)
    segments = []
    for axis in (0, 1):
        for i in range(ceil(low[axis]/step), floor(high[axis]/step)+1):
            a, b = low.copy(), high.copy()
            a[axis] = b[axis] = i * step
            segments.append((camera.project(a), camera.project(b)))
    return np.asarray(segments, np.float32).reshape(-1, 2, 2)


def draw_grid(p, frame):
    if frame.grid is not None:
        p.setPen(pen("instrument.grid", .8, opacity=.26))
        for a, b in frame.grid:
            p.drawLine(QPointF(*a), QPointF(*b))


def compass(view, p, frame):
    cam = frame.camera
    if cam.width < 175 or cam.height < 140:
        return
    size = 15 if cam.width >= 460 else 11
    center = QPointF(cam.width-42, 46)
    coeff = np.asarray(cam.basis) * np.array([[size], [-size], [1.]])
    order = np.argsort(np.abs(coeff[2]))
    for i in order:
        dot = coeff[2, i]
        if abs(dot) < 1.e-6:
            continue
        role = ("instrument.echo.3", "instrument.actual", "instrument.sky")[i]
        pos = center + QPointF(*coeff[:2, i]) * (1. if dot > 0 else -1.)
        u, v = [QPointF(*coeff[:2, j]) for j in range(3) if j != i]
        polygon = QPolygonF([pos-u-v, pos+u-v, pos+u+v, pos-u+v])
        p.setPen(pen("instrument.scope", 1.3))
        p.setBrush(ink(role, .86))
        p.drawPolygon(polygon)
        if abs(dot) >= .45:
            axis = view._text(("axisX", "axisY", "axisZ")[i])
            if dot < 0:
                axis = view._text("negative", axis=axis)
            label(p, QRectF(pos.x()-15, pos.y()-10, 30, 20), axis, "bg.base", "sm", weight="bold")


def ruler(view, p, frame):
    cam = frame.camera
    if cam.width < 190:
        return
    distance = nice_step(44., cam.scale)
    right = QPointF(cam.width-22, cam.height-21)
    left = right-QPointF(distance*cam.scale, 0)
    p.setPen(pen("text.secondary", 1.2))
    p.drawLine(left, right)
    for endpoint in (left, right):
        p.drawLine(endpoint, endpoint-QPointF(0, 6))
    label(p, QRectF((left.x()+right.x())*.5-52, left.y()-25, 104, 20),
          view._text("distance", value=f"{distance:g}"), "text.secondary", "sm")


def legend(view, p, frame):
    if frame.camera.width < 370 or frame.mode not in ("height", "intensity"):
        return
    x, y = 16, frame.camera.height-48
    p.setBrush(ink("bg.base", .92))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(x, y, 190, 36), 6, 6)
    label(p, QRectF(x+4, y+4, 52, 28), view._text(frame.mode), "text.primary", "sm")
    colors = np.array([c.getRgbF()[:3] for c in frame.colors])
    for i in range(32):
        t = i*4/31
        j = min(int(t), 3)
        rgb = colors[j] + (t-j)*(colors[j+1]-colors[j])
        p.fillRect(QRectF(x+56+i*4, y+8, 4.1, 4), QColor.fromRgbF(*rgb))
    height = frame.mode == "height"
    lo, hi = frame.height_range if height else frame.intensity_range
    values = [view._text("distance", value=f"{n:.2f}") if height else f"{n:g}" for n in (lo, hi)]
    if not height or view._height_range:
        values = [view._text(k, value=x) for k, x in zip(("floor", "ceiling"), values)]
    label(p, QRectF(x+56, y+13, 62, 20), values[0], "text.secondary", "xs",
          align=Qt.AlignLeft | Qt.AlignVCenter)
    label(p, QRectF(x+120, y+13, 64, 20), values[1], "text.secondary", "xs",
          align=Qt.AlignRight | Qt.AlignVCenter)
