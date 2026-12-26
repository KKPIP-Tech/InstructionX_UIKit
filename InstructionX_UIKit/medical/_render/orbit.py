# -*- coding: utf-8 -*-
"""三维视口的屏幕空间轨迹球，只在进出公开相机接口时转换欧拉角。"""

from math import atan2, cos, degrees, hypot, pi, sin

import numpy as np
from PySide6.QtCore import QEvent, QPointF, Qt

from .sections import rotation


# 体绘制局部的屏幕右、下、深度方向。网格直接把模型变换到相同的屏幕坐标。
RAY_AXES = np.array([[1., 0., 0.], [0., 0., 1.], [0., -1., 0.]])
RAY_AXES.flags.writeable = False


def _angles(r, previous):
    """Rz Ry Rx 的等价解中保留离上次最近的一组，过极点时不丢失绕轴分量。"""
    length = hypot(r[0, 0], r[1, 0])
    y = degrees(atan2(-r[2, 0], length))
    if length < 1.e-10:
        x = previous[0]
        z = degrees(atan2(-r[0, 1], r[1, 1])) + (x if y > 0 else -x)
    else:
        x = degrees(atan2(r[2, 1], r[2, 2]))
        z = degrees(atan2(r[1, 0], r[0, 0]))

    def near(values):
        return tuple(a+((b-a+180.) % 360.-180.) for a, b in zip(previous, values))

    return min(near((x, y, z)), near((x+180., 180.-y, z+180.)),
               key=lambda v: sum((a-b)**2 for a, b in zip(previous, v)))


def orbit(angles, dx, dy, scale, *, ray=False):
    """前表面跟随指针，围绕当前屏幕切向轴旋转，直线位移不依赖事件频率。"""
    length = hypot(dx, dy)
    if not length:
        return angles
    a, b = dy/length, -dx/length
    angle = length*scale
    s, c = sin(angle), cos(angle)
    t = 1.-c
    delta = np.array([[c+a*a*t, a*b*t, b*s],
                      [a*b*t, c+b*b*t, -a*s],
                      [-b*s, a*s, c]])
    start = rotation(angles)
    r = start @ RAY_AXES @ delta.T @ RAY_AXES.T if ray else delta @ start
    return _angles(r, angles)


def navigation_tool(event, left="rotate"):
    """中键始终可转动三维视图，不抢占左键的测量、裁剪或标注。"""
    if event.button() == Qt.MiddleButton:
        return "pan" if event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier) else "rotate"
    if event.button() == Qt.LeftButton:
        return left
    return None


class CameraInput:
    """只在三维手势期间接管取消和缩放中的平移基准。保持拖出绘图区后的正常松手。"""

    def event(self, event):
        kind = event.type()
        if isinstance(getattr(self, "_drag", None), CameraDrag):
            if kind in (QEvent.UngrabMouse, QEvent.WindowDeactivate, QEvent.Hide, QEvent.EnabledChange):
                self._drag = None
            elif kind == QEvent.KeyPress and event.key() == Qt.Key_Escape:
                self._drag = None
                event.accept()
                return True
            elif kind == QEvent.MouseMove and not event.buttons() & self._drag.button:
                # 失去系统捕获后可能没有松手事件，后续悬停不得继续移动模型。
                self._drag = None
        return super().event(event)

    def _wheel_camera(self, event, apply, rect, zoom, pan, **limits):
        drag = self._drag
        anchor = wheel_zoom(event, apply, rect, zoom, pan, **limits)
        if anchor is not None and drag is self._drag and isinstance(drag, CameraDrag) and drag.tool == "pan":
            # 混合输入时，缩放已将目标移至新锚点。后续平移从锚点继续。
            drag.pan = (anchor.x()-drag.last[0], anchor.y()-drag.last[1])


class CameraDrag:
    """按下时固定视口灵敏度，旋转逐段更新屏幕轴，松开时补齐最后的坐标。"""

    def __init__(self, event, tool, rect, angles, pan=(0., 0.), *, ray=False):
        self.button = event.button()
        self.tool = tool
        self.start = QPointF(event.position())
        self.angles = angles
        self.pan = pan
        self.ray = ray
        self.scale = min(pi/360, 2.6/max(1., min(rect.width(), rect.height())))
        self.last = (0., 0.)
        self.moved = False

    def update(self, point, apply):
        dx, dy = (point-self.start).toTuple()
        if self.last == (dx, dy):
            return
        if not self.moved and self.button == Qt.LeftButton and hypot(dx, dy) < 2.:
            return
        self.moved = True
        old_x, old_y = self.last
        self.last = (dx, dy)
        if self.tool == "pan":
            apply(pan=(self.pan[0]+dx, self.pan[1]+dy))
        else:
            # 按各段的屏幕切向旋转。若一直用起点到当前位置的弦，超过半圈再转弯会反向。
            self.angles = orbit(self.angles, dx-old_x, dy-old_y, self.scale, ray=self.ray)
            apply(angles=self.angles)

    def finish(self, event, apply):
        self.update(event.position(), apply)
        return self.button == Qt.LeftButton and not self.moved


def pan_pair(value):
    """相机平移始终用逻辑像素，保留跨屏幕小数位置。"""
    xy = tuple(map(float, value))
    if len(xy) != 2 or not np.isfinite(xy).all():
        raise ValueError("camera.pan")
    return xy


def wheel_zoom(event, apply, rect, zoom, pan, *, minimum=.05, maximum=64.):
    """滚轮或触控板围绕光标位置缩放。旋转中心相对于图像保持不变。"""
    pixels = event.pixelDelta().y()
    steps = pixels/100. if pixels else event.angleDelta().y()/120.
    if not steps:
        event.ignore()
        return
    target = min(maximum, max(minimum, zoom*1.15**max(-6., min(6., steps))))
    if target != zoom:
        offset = event.position()-rect.center()
        anchor = offset-(offset-QPointF(*pan))*(target/zoom)
        apply(zoom=target, pan=anchor.toTuple())
        event.accept()
        return anchor
    event.accept()
    return None
