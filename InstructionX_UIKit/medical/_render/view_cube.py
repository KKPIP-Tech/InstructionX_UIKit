# -*- coding: utf-8 -*-
"""正交方向方片。每面对应一个坐标平面，以相机所在侧选择正、反面。"""

from dataclasses import dataclass
from math import sqrt

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from .controls import box
from .view import ink, label, pen


_SIDES = (("rightLetter", "leftLetter"), ("anteriorLetter", "posteriorLetter"),
          ("footLetter", "headLetter"))
_PLANES = ("Sagittal", "Coronal", "Axial")
_COLORS = ("medical.rose", "medical.mint", "medical.cyan")
_AXES = ("meshAxisX", "meshAxisY", "meshAxisZ")


@dataclass(frozen=True, slots=True)
class Face:
    axis: int
    sign: int
    area: float
    mark: str
    points: tuple
    center: QPointF


def ray_basis(ray):
    """列分别为坐标系的三根基向量，第三行的正方向由眼睛指向模型。"""
    return np.stack((ray.right, ray.down, ray.aim)) @ ray.grid.axes


def faces(basis, text, *, anatomical):
    """沿用图像的相机基。各面正投影后保持共边，背向相机和退化的面不参与绘制。"""
    result = []
    for axis in range(3):
        dot = float(basis[2, axis])
        if abs(dot) < 1.e-7:
            continue
        sign = 1 if dot < 0 else -1
        if anatomical:
            mark = text(_SIDES[axis][int(sign > 0)])
        else:
            mark = text("orientationPositive" if sign > 0 else "orientationNegative",
                        axis=text(_AXES[axis]))
        center = sign*basis[:2, axis]
        u, v = (basis[:2, j] for j in range(3) if j != axis)
        corners = (center-u-v, center+u-v, center+u+v, center-u+v)
        result.append(Face(axis, sign, abs(dot), mark, tuple(QPointF(*p) for p in corners),
                           QPointF(*center)))
    return tuple(sorted(result, key=lambda f: f.area))


def caption(face, text, *, anatomical):
    tilted = face.area < 1.-1.e-6
    if anatomical:
        name = text("orientation"+_PLANES[face.axis]+("Tilt" if tilted else ""))
        return text("orientationOblique" if tilted else "orientationView", plane=name, face=face.mark)
    a, b = [text(key) for i, key in enumerate(_AXES) if i != face.axis]
    name = text("orientationObliquePlane" if tilted else "orientationPlane", u=a, v=b)
    return text("orientationView", plane=name, face=face.mark)


def draw_cube(p, rect, basis, text, *, anatomical=False, compact=False):
    """以逻辑像素在左下角绘制可见方片。正视一个面时只显示该面，避免靠固定倾角误导。"""
    if rect.width() < 112 or rect.height() < 98:
        return
    visible = faces(basis, text, anatomical=anatomical)
    if not visible:
        return
    small = compact or rect.width() < 340 or rect.height() < 225
    side = min(38. if small else 51., rect.width()*.21, (rect.height()-52.)/sqrt(3.))
    half = side*.5
    full = sqrt(3.)*side
    foot = 22 if rect.height() >= 130 else 0
    x = rect.left()+full*.5+(9 if small else 15)
    center = QPointF(x, rect.bottom()-full*.5-foot-8)
    with_text = []
    for face in visible:
        role = _COLORS[face.axis]
        quad = QPolygonF([center+pt*half for pt in face.points])
        p.setPen(pen("medical.image", 2.4))
        p.setBrush(ink("medical.mesh", .92))
        p.drawPolygon(quad)
        p.setPen(pen(role, 1.1))
        p.setBrush(ink(role, .22+.54*face.area))
        p.drawPolygon(quad)
        if face.area*side >= (13 if anatomical else 18):
            with_text.append(face)
    p.setBrush(Qt.NoBrush)
    for face in with_text:
        pos = center+face.center*half
        r = QRectF(pos.x()-side*.5, pos.y()-10, side, 20)
        role = "medical.image" if face.area >= .56 else "medical.bright"
        label(p, r, face.mark, role, "md" if face is visible[-1] and not small else "sm", weight="bold")
    if foot:
        desc = caption(visible[-1], text, anatomical=anatomical)
        scale = "xs" if small else "sm"
        span = label(p, QRectF(), desc, "medical.bright", scale, weight="semibold")
        width = min(rect.width()-12., 148. if small else 186., span+14.)
        area = QRectF(max(rect.left()+6, x-width*.5), rect.bottom()-foot-5, width, foot)
        box(p, area, "medical.mesh", alpha=.9)
        label(p, area.adjusted(4, 0, -4, 0), desc, "medical.bright", scale, weight="semibold")
