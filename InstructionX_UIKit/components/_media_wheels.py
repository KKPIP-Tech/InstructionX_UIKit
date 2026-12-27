# -*- coding: utf-8 -*-
"""调色的三段色轮和亮度曲线图。盘面按色相和半径生成数据颜色，标识沿用主题。"""

from dataclasses import replace
from functools import lru_cache
from math import hypot

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QImage

from ..i18n import tr
from ..media._surface import Surface, ink
from ..media.edits import identity
from ..media.grading import ColorWheel, TonePoint
from ..media.sequence import EditConflict
from ..theme import T


@lru_cache(maxsize=6)
def _spectrum(size):
    """生成 HSV 方向图，圆盘外边缘以物理像素覆盖率抗锯齿。"""
    axis = np.arange(size, dtype=np.float32)-size/2+.5
    x, y = np.meshgrid(axis, -axis)
    r = np.hypot(x, y)
    hue = np.arctan2(y, x)*3/np.pi
    amount = np.clip(r*2/size, 0, 1)
    saturation = amount*np.where(amount > .86, .84, .46)
    image = QImage(size, size, QImage.Format_RGBA8888)
    pixels = np.frombuffer(image.bits(), np.uint8).reshape(size, size, 4)
    for i, offset in enumerate((0, 4, 2)):
        a = np.clip(np.abs((hue+offset) % 6-3)-1, 0, 1)
        pixels[..., i] = np.rint(255*(1-saturation*(1-a)))
    pixels[..., 3] = np.rint(255*np.clip(size/2-r+.5, 0, 1))
    return image


class _EditorPlot(Surface):
    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner, self.drag = owner, None

    def event(self, event):
        if (event.type() in (QEvent.Hide, QEvent.WindowDeactivate, QEvent.UngrabMouse, QEvent.FocusOut)
                and getattr(self, "drag", None)):
            self.drag = None
            self.owner.cancel_edit()
        return super().event(event)


class Wheels(_EditorPlot):
    keys = ("gradeLows", "gradeMids", "gradeHighs")

    def __init__(self, owner, backend):
        super().__init__(owner, backend)
        self.setMinimumHeight(154)

    def _areas(self):
        ids = range(3) if self.width() >= 310 else (self.owner._band,)
        width = self.width()/len(ids)
        d = max(30., min(width-20., self.height()-58., 146.))
        return [(key, QRectF((i+.5)*width-d/2, (self.height()-d)/2, d, d)) for i, key in enumerate(ids)]

    def _draw(self, p):
        p.box(QRectF(self.rect()), "bg.subtle", T("radius.md"))
        layer = self.owner.draft_layer()
        if not layer:
            p.text(QRectF(self.rect()), tr(self, "media.empty"), "text.secondary", "center")
            return
        for i, r in self._areas():
            p.image(r, _spectrum(max(32, round(r.width()*self.devicePixelRatioF()))))
            x, y = r.center().toTuple()
            active = self.owner._band == i
            p.text(QRectF(x-r.width()/2, 2, r.width(), 24), tr(self, "media."+self.keys[i]),
                   "primary" if active else "text.primary", "center", "sm", True)
            p.line(r.left(), y, r.right(), y, ink("text.primary", .36))
            p.line(x, r.top(), x, r.bottom(), ink("text.primary", .36))
            wheel = layer.wheels[i]
            px, py = x+wheel.x*r.width()/2, y-wheel.y*r.height()/2
            p.dot(px, py, 5, "bg.base", border="text.primary", width=2)
            p.text(QRectF(x-50, self.height()-26, 100, 24), f"{wheel.lift:+.3f}", "text.secondary", "center")
            if active and self.hasFocus():
                p.dot(x, y, r.width()/2+4, None, border="primary", width=2)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self.owner._editable():
            return
        for i, r in self._areas():
            if hypot(*(event.position()-r.center()).toTuple()) <= r.width()/2+4:
                self.setFocus(Qt.MouseFocusReason)
                self.drag = i, r, self.owner.active_layer()
                self.owner._select_band(i)
                self._move(event.position())
                break

    def _move(self, pos):
        i, r, layer = self.drag
        x, y = (pos-r.center()).toTuple()
        wheel = ColorWheel(x*2/r.width(), -y*2/r.height(), layer.wheels[i].lift)
        self.owner._publish(layer.wheel(i, wheel), "wheel", preview=True)

    def mouseMoveEvent(self, event):
        if self.drag:
            self._move(event.position())

    def mouseReleaseEvent(self, event):
        if self.drag:
            self._move(event.position())
            self.drag = None
            self.owner.commit_edit()


class ToneCurve(_EditorPlot):
    def __init__(self, owner, backend):
        super().__init__(owner, backend)
        self.setMinimumHeight(122)
        self.setMinimumWidth(126)

    def area(self):
        return QRectF(12, 24, max(1, self.width()-24), max(1, self.height()-36))

    def _xy(self, point):
        r = self.area()
        return QPointF(r.left()+r.width()*point.x, r.bottom()-r.height()*point.y)

    def _at(self, point):
        r = self.area()
        return max(0., min(1., (point.x()-r.x())/r.width())), max(0., min(1., (r.bottom()-point.y())/r.height()))

    def _draw(self, p):
        r = self.area()
        p.text(QRectF(12, 0, r.width(), 20), tr(self, "media.gradeCurve"), "text.primary", "left", "sm", True)
        p.box(r, "bg.subtle", T("radius.sm"))
        for i in range(5):
            x, y = r.left()+r.width()*i/4, r.top()+r.height()*i/4
            p.line(r.left(), y, r.right(), y)
            p.line(x, r.top(), x, r.bottom())
        p.line(r.left(), r.bottom(), r.right(), r.top(), "border.strong")
        layer = self.owner.draft_layer()
        if layer:
            pts = [self._xy(point).toTuple() for point in layer.points]
            p.polygon(pts, border="primary", width=2, closed=False)
            for (x, y), point in zip(pts, layer.points):
                p.dot(x, y, 5, "primary" if point.id == self.owner._point else "bg.base", border="primary", width=2)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self.owner._editable():
            return
        self.setFocus(Qt.MouseFocusReason)
        layer = self.owner.active_layer()
        pos = event.position()
        target = min(layer.points, key=lambda k: (pos-self._xy(k)).manhattanLength())
        if (pos-self._xy(target)).manhattanLength() > 12:
            x, y = self._at(pos)
            if not self.area().contains(pos):
                return
            target = TonePoint(identity(), x, y)
            try:
                layer = replace(layer, points=tuple(sorted((*layer.points, target), key=lambda p: p.x)))
            except EditConflict:
                self.owner._error_point(x)
                return
            self.owner._point = target.id
            self.owner._publish(layer, "curve", preview=True)
        self.drag = layer, target, pos
        self.owner._point = target.id
        self.owner._refresh_point()

    def mouseMoveEvent(self, event):
        if not self.drag:
            return
        layer, target, pos = self.drag
        x, y = self._at(self._xy(target)+event.position()-pos)
        if target.x in (0., 1.):
            x = target.x
        try:
            candidate = layer.point(target.id, x, y)
            self.owner._publish(candidate, "curve", preview=True)
        except EditConflict:
            self.owner._error_point(x)

    def mouseReleaseEvent(self, event):
        if self.drag:
            self.mouseMoveEvent(event)
            self.drag = None
            self.owner.commit_edit()
