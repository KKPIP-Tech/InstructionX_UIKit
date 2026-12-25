# -*- coding: utf-8 -*-
"""多平面重建的布局、角标和高亮。软件与设备共享切面几何。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QTransform

from ._image_geometry import draw_compass, orientation
from ._render.controls import box
from ._render.sampling import draw_scene
from ._render.sections import _NAMES
from ._render.view import clipped, ink, label, pen
from ._wave_scene import line
from .documents import Geometry


def compass(grid, part, text):
    a = np.eye(4)
    a[:3, 0] = part.u/part.rect.width()
    a[:3, 1] = part.v/part.rect.height()
    a[:3, 2] = part.normal
    geo = grid.volume.geometry
    return orientation(Geometry(a, geo.space, geo.unit, geo.calibration), QTransform(), text)


def lines(p, part, point, *, extra=False):
    r = part.rect
    c = part.screen(point)
    if not r.contains(c):
        return
    x, y = c.toTuple()
    xRole, yRole = {"axial": ("medical.amber", "medical.mint"),
                    "coronal": ("medical.amber", "medical.cyan"),
                    "sagittal": ("medical.mint", "medical.cyan")}[part.name]
    gap = 9 if extra else 7
    for role, path in ((xRole, ((x, r.y()+30, x, y-gap), (x, y+gap, x, r.bottom()-30))),
                       (yRole, ((r.x()+36, y, x-gap, y), (x+gap, y, r.right()-36, y)))):
        p.setPen(pen(role, 1.2))
        for x0, y0, x1, y1 in path:
            if x1 > x0 or y1 > y0:
                line(p, x0, y0, x1, y1)
    p.setPen(pen("medical.bright", 1))
    p.drawEllipse(QRectF(x-gap, y-gap, gap*2, gap*2))
    p.setBrush(ink("medical.image"))
    p.drawEllipse(QRectF(x-2.5, y-2.5, 5, 5))
    if extra:
        for role, a, b in ((xRole, x, y-55), (yRole, x+55, y)):
            p.setPen(pen(role, 1.3))
            p.drawEllipse(QRectF(a-4, b-4, 8, 8))
    p.setBrush(Qt.NoBrush)


def axes(p, origin, directions, text, scale=38):
    for (x, y), key, role in zip(directions, ("leftLetter", "posteriorLetter", "headLetter"),
                                   ("medical.rose", "medical.mint", "medical.cyan")):
        tip = origin + QPointF(x*scale, y*scale)
        p.setPen(pen(role, 1.5))
        p.drawLine(origin, tip)
        p.setBrush(ink(role))
        p.drawEllipse(QRectF(tip.x()-2, tip.y()-2, 4, 4))
        mag = max(.001, (x*x+y*y)**.5)
        mark = origin + QPointF(x*(scale+14/mag), y*(scale+14/mag))
        label(p, QRectF(mark.x()-9, mark.y()-8, 18, 16), text(key), role, "xs", weight="bold")
    p.setBrush(Qt.NoBrush)


class MprScene:
    def _regions(self):
        w, h = float(self.width()), float(self.height())
        if self._layout in _NAMES:
            return {self._layout: QRectF(0, 0, w, h)}
        bar = min(50., h*.22)
        height = h-bar
        if self._layout == "linked":
            left = w*2/3
            return dict(axial=QRectF(0, bar, left, height),
                        coronal=QRectF(left, bar, w-left, height*.5),
                        sagittal=QRectF(left, bar+height*.5, w-left, height*.5))
        return {name: QRectF((i%2)*w*.5, bar+i//2*height*.5, w*.5, height*.5)
                for i, name in enumerate((*_NAMES, "spaceView"))}

    def _paint(self, p):
        p.fillRect(QRectF(self.rect()), ink("medical.image"))
        scene = self._layer()
        if scene is not None:
            draw_scene(p, scene, self.devicePixelRatioF())
        self._overlay(p)

    def _overlay(self, p):
        self._buttons.clear()
        r = QRectF(self.rect())
        if not self._grid:
            p.fillRect(r, ink("medical.image"))
            label(p, r, self._text("badVolume" if self._bad else "emptyVolume"), "medical.caption")
        else:
            scene = self._layer()
            for part in scene.parts:
                with clipped(p, part.rect):
                    self._decorate(p, part)
        if self._layout not in _NAMES:
            self._bar(p)
        if self._failure:
            label(p, QRectF(r.right()-168, r.bottom()-30, 152, 22),
                  self._text("volumeSoftware"), "medical.amber", "sm")

    def _decorate(self, p, part):
        name, r = part.name, part.rect
        active = name == self._active_name and self._layout == "grid"
        box(p, r.adjusted(.5, .5, -.5, -.5), None, "medical.cyan" if active else "medical.grid", 0)
        if r.height() < 52 or r.width() < 86:
            return
        title = self._text(name)
        label(p, QRectF(r.x()+14, r.y()+6, r.width()*.4, 25), title, "medical.bright", "sm",
              align=Qt.AlignLeft | Qt.AlignVCenter, weight="semibold")
        if name == "spaceView":
            if self.volume.geometry.space in ("LPS", "RAS"):
                axes(p, QPointF(r.x()+54, r.bottom()-54), part.directions(), self._text)
            if r.width() > 178:
                tag = QRectF(r.right()-122, r.bottom()-42, 104, 26)
                box(p, tag, "medical.bar")
                label(p, tag, self._text("spaceLink"), "medical.mint", "sm")
            value = self._text("cropView")
            pos = part.project(self._world)
            uv = self._grid.texture(self._world)
            if (uv >= part.lo).all() and (uv <= part.hi).all():
                p.setPen(pen("medical.mint", 1.2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QRectF(pos.x()-4, pos.y()-4, 8, 8))
        else:
            state = compass(self._grid, part, self._text)
            if self._axis:
                self._axis._slice(p, part, state)
            else:
                draw_compass(p, r, state, self.volume.geometry.unit, show=(True, False))
            if self._crosshair is not None:
                if self._crosshair.visible:
                    self._crosshair._slice(p, part)
            else:
                lines(p, part, self._world)
            idx = int(np.argmax(abs(self._grid.inverse @ part.normal)))
            number = int(round(self._grid.index(self._world)[idx]))+1
            total = self._grid.shape[idx]
            value = f"{number:0{len(str(total))}d} / {total}"
            if self._projection != "plane":
                value = f"{self._thickness:g} {self.volume.geometry.unit}  ·  {self._projection.upper()}"
            elif any(self._angles):
                value = self._text("oblique")
            elif self._layout == "linked":
                value = ""
        if r.width() > 230:
            label(p, QRectF(r.center().x()+26, r.y()+6, r.width()*.5-40, 24), value,
                  "medical.caption", "sm", align=Qt.AlignRight | Qt.AlignVCenter)

    def _bar(self, p):
        cross = self._crosshair if self._layout == "linked" else None
        title = self._text("positionTitle" if cross else "mpr")
        w, h = self.width(), min(50., self.height()*.22)
        p.fillRect(QRectF(0, 0, w, h), ink("bg.base"))
        names, active = (cross._options() if cross else
                         (("orthogonal", "oblique", "thick"), self._mode))
        width = min(94., max(42., (w-100.)/3))
        start = w-90-width*3
        if start > 104:
            label(p, QRectF(16, 0, min(start-18, 160), h), title, "medical.ink", "title.sm",
                  align=Qt.AlignLeft | Qt.AlignVCenter, weight="bold")
        if start > 300:
            caption = self._text("crossLink" if cross else "mprSync")
            caption += (" / "+self._title if self._title else "")
            label(p, QRectF(172, 0, start-186, h), caption, "medical.muted", "sm",
                  align=Qt.AlignLeft | Qt.AlignVCenter)
        y = h*.5-15
        box(p, QRectF(start, y, 3*width, 30), "bg.muted")
        for i, key in enumerate(names):
            self._button(p, QRectF(start+i*width+1, y+1, width-2, 28), key,
                         self._text(key), active == key, compact=True)
        key = "centerPosition" if cross else "reset"
        self._button(p, QRectF(w-78, y, 66, 30), key, self._text(key))
