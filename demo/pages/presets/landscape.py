# -*- coding: utf-8 -*-
"""按当前像素密度实时绘制的纸雕风景，供阅读页和作品集用作插图。"""

from math import cos, pi, sin
from random import Random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit.theme import T, ThemeManager

from ...manual.primitives import ink


def blend(a, b, ratio):
    """在两个令牌色之间插值。"""
    return QColor.fromRgbF(*(x + (y - x) * ratio
                             for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))


def paint_scene(p, bounds, style, variant, zoom=0.0):
    """从背景到前景绘制不同景深。日轮保持正圆，山脊随画幅等比取样。"""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(bounds, T("radius.lg"), T("radius.lg"))
    p.setClipPath(clip)
    p.translate(bounds.center())
    p.scale(1 + zoom * .045, 1 + zoom * .045)
    w, h = bounds.width(), bounds.height()
    p.translate(-w / 2, -h / 2)
    hue, warm = {
        "primary": ("primary", "success"), "success": ("success", "primary"),
        "danger": ("danger", "warning"), "warning": ("warning", "danger"),
    }[style]
    accent, low = ink(hue), ink(warm)
    light = ink("bg.base")
    dark = ink("text.primary")
    if light.lightnessF() < dark.lightnessF():
        light, dark = dark, light
    night = variant % 5 == 3
    sky = QLinearGradient(0, 0, 0, h)
    top = blend(dark, accent, .36) if night else blend(light, accent, .58)
    horizon = blend(accent, low, .35) if night else blend(light, ink("warning"), .19)
    sky.setColorAt(0, top)
    sky.setColorAt(.68, horizon)
    sky.setColorAt(1, light)
    p.fillRect(QRectF(0, 0, w, h), sky)
    p.setPen(Qt.NoPen)
    p.setBrush(light)
    if night:
        sky_points = Random(variant)
        for i in range(43):
            at = QPointF(w * sky_points.random(), .51 * h * sky_points.random())
            dot = .5 + .36 * (i % 3)
            p.drawEllipse(at, dot, dot)
    x = (.24 + .115 * (variant * 7 % 5)) * w
    r = min(w * .125, h * (.14 if night else .18))
    y = (.27 + variant % 3 * .055) * h
    glow = QColor(light)
    glow.setAlphaF(.12)
    p.setBrush(glow)
    for size in (1.25, 1.55):
        p.drawEllipse(QPointF(x, y), r * size, r * size)
    p.setBrush(light if night else blend(light, ink("warning"), .06))
    p.drawEllipse(QPointF(x, y), r, r)

    for depth in range(4):
        base = (.44 + .115 * depth) * h
        height = h * (.115 + .05 * sin(variant + depth))
        phase = depth * 1.83 + variant * 2.4
        ridge = QPainterPath(QPointF(0, h))
        for step in range(101):
            t = step / 100
            a = t * pi * (1.6 + .25 * (variant % 3)) + phase
            wave = sin(a) + .36 * cos(a * 2.35) + .17 * sin(a * 4.5)
            if variant % 3 == 0:
                wave += .07 * cos(23 * a)
            ridge.lineTo(w * t, base + height * wave)
        ridge.lineTo(w, h)
        ridge.closeSubpath()
        shade = blend(accent, low, .21 * depth)
        fg = blend(shade, dark, .18 + .13 * depth)
        p.fillPath(ridge, blend(horizon, fg, (.28, .52, .8, 1.)[depth]))

    if variant % 3 == 1:
        # 湖面与水平的反射光。
        lake = QLinearGradient(0, h * .66, 0, h)
        lake.setColorAt(0, blend(horizon, light, .22))
        lake.setColorAt(1, accent)
        p.fillRect(QRectF(0, h * .66, w, h * .34), lake)
        p.setPen(QPen(light, 1.25))
        p.setOpacity(.62)
        for i in range(14):
            half = (.23 + .55 * (1 + cos(i * 3.27))) * r
            center = x + .4 * r * sin(i * 6.92)
            yy = h * (.67 + i * .023)
            p.drawLine(QPointF(center - half, yy), QPointF(center + half, yy))
    elif variant % 3 == 0:
        # 近景松林。
        p.setPen(Qt.NoPen)
        p.setBrush(blend(accent, dark, .8))
        forest = Random(variant)
        count = max(18, round(w / max(4., h * .048)))
        ground = QPainterPath(QPointF(0, h))
        for i in range(count + 1):
            u = i / count
            base = h * (.89 + .06 * cos(1.6 * pi * u + variant))
            tall = h * (.05 + .14 * forest.random() + .04 * sin(6 * u + variant))
            mid = u * w
            ground.lineTo(mid, base - tall * .08)
            pine = QPainterPath(QPointF(mid, base - tall))
            for side in (1, -1):
                points = []
                for fraction in (.3, .55, .8, 1.):
                    offset = tall * fraction * .22 * side
                    branch = base - tall * (1 - fraction)
                    points.append((mid + offset, branch))
                    points.append((mid + offset * .44, branch - .055 * tall))
                for px, py in (points if side == 1 else reversed(points)):
                    pine.lineTo(px, py)
            pine.closeSubpath()
            p.drawPath(pine)
        ground.lineTo(w, h)
        ground.closeSubpath()
        p.drawPath(ground)
    if not night:
        p.setPen(QPen(blend(dark, accent, .4), 1.25))
        p.setBrush(Qt.NoBrush)
        p.setOpacity(.72)
        for i in range(3):
            xx = (w * (.77 if x < .5 * w else .2)) + i * 10
            yy = h * .2 + sin(4 * i) * 7
            bird = QPainterPath(QPointF(xx - 4, yy - 2))
            bird.quadTo(xx, yy - 2, xx + 1, yy + 1)
            bird.quadTo(xx + 2, yy - 2, xx + 6, yy - 2)
            p.drawPath(bird)
    p.restore()


class Landscape(QWidget):
    def __init__(self, style="primary", variant=0, parent=None):
        super().__init__(parent)
        self.style_key, self.variant = style, variant
        self.setMinimumHeight(T("space.16") * 2)
        ThemeManager.instance().theme_changed.connect(self.update)

    def paintEvent(self, event):
        painter = QPainter(self)
        paint_scene(painter, QRectF(self.rect()), self.style_key, self.variant)
        painter.end()
