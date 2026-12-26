# -*- coding: utf-8 -*-
"""体绘制画面和同一相机空间的裁剪线框。"""

from PySide6.QtCore import QRectF, Qt

from ._render.view_cube import draw_cube, ray_basis
from ._render.controls import box
from ._render.sampling import draw_scene
from ._render.view import clipped, ink, label, pen
from ._wave_scene import line

_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter


class VolumeSceneUI:
    def _region(self):
        if not self._controls:
            return QRectF(self.rect())
        side = min(346, max(258, self.width()*.285)) if self.width() >= 650 else 0
        top = min(50, self.height()*.2)
        return QRectF(0., top, max(1, self.width()-side), max(1, self.height()-top))

    def _paint(self, p):
        p.fillRect(QRectF(self.rect()), ink("medical.image"))
        if self._grid:
            draw_scene(p, self._layer(), self.devicePixelRatioF())
            for layer in self._layers:
                if layer.visible and hasattr(layer, "_paint_reference"):
                    layer._paint_reference(p, self._layer())
        self._overlay(p)

    def _overlay(self, p):
        self._buttons.clear()
        self._tracks.clear()
        r = self._region()
        if self.volume:
            with clipped(p, r):
                self._canvas(p, r)
                for layer in self._layers:
                    if layer.visible and hasattr(layer, "_decorate_part"):
                        layer._decorate_part(p, self._layer().parts[0])
        else:
            p.fillRect(r, ink("medical.image"))
            key = "badVolume" if self._issue == "volume.geometry" else (
                "volumeLimited" if self._issue else "emptyVolume")
            label(p, r, self._text(key), "medical.caption")
        if self._controls:
            self._header(p, r)
            if self.width() > r.width() or self._side:
                left = r.width() if self.width() > r.width() else max(0, self.width()-260)
                self._inspector(p, QRectF(left, r.y(), self.width()-left, r.height()))

    def _canvas(self, p, r):
        ray = self._layer().parts[0]
        if self._visible_box:
            corners = ray.corners()
            for i, pt in enumerate(corners):
                for bit in (4, 2, 1):
                    if not i & bit:
                        p.setPen(pen("medical.cyan", .9))
                        p.drawLine(pt, corners[i | bit])
            for i, pt in enumerate(corners):
                box(p, QRectF(pt.x()-4, pt.y()-4, 8, 8),
                    "medical.cyan" if i == self._corner else "medical.image", "medical.cyan", 1)
        draw_cube(p, r, ray_basis(ray), self._text, anatomical=self.volume.geometry.space in ("LPS", "RAS"))
        if self._pick:
            pt = ray.project(self._pick["world"])
            p.setPen(pen("medical.mint", 1.6))
            p.drawEllipse(QRectF(pt.x()-6, pt.y()-6, 12, 12))
            text = f'{self._pick["value"]:.5g} {self._pick["unit"]}'
            tag = QRectF(min(r.right()-134, pt.x()+12), max(r.y()+40, pt.y()-30), 128, 28)
            box(p, tag, "medical.bar", "medical.mint")
            label(p, tag, text, "medical.mint", "sm")
        if not self._controls:
            return
        w = r.width()*.5-20
        value = self._text("volumeAngle", x=round(self._angles[0])%360, y=round(self._angles[2])%360)
        label(p, QRectF(14, r.y()+7, w, 24), value, "medical.bright", "sm", align=_LEFT, weight="medium")
        x, y, z = self._grid.shape
        hint = self._text("volumeDimensions", x=x, y=y, z=z, bits=self.volume.voxels.dtype.itemsize*8)
        label(p, QRectF(r.right()-w-14, r.y()+7, w, 24), hint, "medical.caption", "sm", align=_RIGHT)
        desc = (self._text("volumeProjectionHint", mode=self._text("volumePerspective"), fov=round(self._fov))
                if self._perspective else self._text("volumeOrthogonal"))
        if self._failure:
            desc = self._text("volumeSoftware")
        label(p, QRectF(r.right()-w-14, r.bottom()-38, w, 22), desc, "medical.caption", "sm", align=_RIGHT)

    def _header(self, p, r):
        w, h = self.width(), r.y()
        y = h*.5-15
        p.fillRect(QRectF(0, 0, w, h), ink("bg.base"))
        span = min(100, (w-104)/3 if w >= 650 else max(44, (w-164)/3))
        x = w-span*3-96
        if w < 650:
            self._button(p, QRectF(6, y, max(28, x-14), 30), "panel", self._text("openTools"),
                         active=self._side)
        else:
            label(p, QRectF(16, 0, 156, h), self._text("volumeTitle"), "medical.ink", "title.sm",
                  align=_LEFT, weight="bold")
            label(p, QRectF(172, 0, x-184, h), self._title, "medical.muted", "sm", align=_LEFT)
        box(p, QRectF(x, y, span*3, 30), "bg.muted")
        for i, (key, title) in enumerate((("composite", self._text("volumeRender")),
                                          ("mip", self._text("volumeMIP")), ("minip", self._text("volumeMinIP")))):
            self._button(p, QRectF(x+span*i+1, y+1, span-2, 28), key, title, self._mode == key, compact=True)
        self._button(p, QRectF(w-82, y, 68, 30), "reset", self._text("reset"))

    def _track(self, p, r, values, keys, name):
        x, y = r.x(), r.center().y()
        p.setPen(pen("border.strong", 3))
        line(p, x, y, r.right(), y)
        p.setPen(pen("primary", 3))
        line(p, x+(values[0]*r.width() if len(values) > 1 else 0), y, x+values[-1]*r.width(), y)
        for value, key in zip(values, keys):
            self._buttons["track."+key] = r, name
            self._tracks[key] = r
            size = 7 if self._focus == "track."+key and self.hasFocus() else 5
            p.setPen(pen("primary", 1.7))
            p.setBrush(ink("bg.base"))
            p.drawEllipse(QRectF(x+value*r.width()-size, y-size, size*2, size*2))
        p.setBrush(Qt.NoBrush)

    def _inspector(self, p, rect):
        p.fillRect(rect, ink("bg.base"))
        x = rect.left()+18
        w = rect.width()-36
        step = max(22., min(47., (rect.height()-16)/11))
        y = rect.top()+8
        def title(name, value, heading=False):
            label(p, QRectF(x, y, w*.56, step), name, "medical.ink" if heading else "medical.muted",
                  "md" if heading else "sm", align=_LEFT, weight="semibold" if heading else "regular")
            label(p, QRectF(x+w*.55, y, w*.45, step), value, "primary", "sm", align=_RIGHT)
        if rect.height() > 356:
            title(self._text("volumeOptions"), self._text("volumeCustom" if self._curve else "volumePreset"), True)
            y += step
            p.setPen(pen("border", 1))
            line(p, x, y, x+w, y)
        if rect.height() > 400:
            title(self._text("volumeProjection"), "")
            y += step*.85
        for i, name in enumerate(("volumeOrthogonal", "volumePerspective")):
            self._button(p, QRectF(x+i*w*.5, y+1, w*.5, min(30, step-2)), name,
                         self._text(name), self._perspective == bool(i), compact=True)
        y += step
        for key, text, detail, value in (("fov", "volumeFov", f"{self._fov:.0f}°", (self._fov-5)/115),
                                         ("alpha", "volumeOpacity", f"{self._opacity*100:.0f}%", self._opacity)):
            title(self._text(text), detail)
            y += step*.53
            self._track(p, QRectF(x+6, y+step*.2, w-12, step*.6), (value,), (key,), self._text(text))
            y += step*.86
        p.setPen(pen("border", 1))
        line(p, x, y, x+w, y)
        y += 3
        self._buttons["volumeShowBox"] = QRectF(x, y, w, step), self._text("volumeShowBox")
        mid = y+step*.5
        box(p, QRectF(x, mid-7, 14, 14), "primary" if self._visible_box else "bg.base", "primary", 3)
        if self._visible_box:
            p.setPen(pen("bg.base", 1.4))
            line(p, x+3, mid, x+6, mid+4)
            line(p, x+6, mid+4, x+11, mid-4)
        label(p, QRectF(x+22, y, w-22, step), self._text("volumeShowBox"), "medical.ink", "sm",
              align=_LEFT, weight="semibold")
        y += step
        for i, (lo, hi) in enumerate(self._crop):
            letter = "XYZ"[i]
            name = self._text("volumeCropAxis", axis=letter)
            label(p, QRectF(x, y, 20, step), letter, "primary", "sm", weight="bold", align=_LEFT)
            self._track(p, QRectF(x+28, y+step*.18, max(26, w-117), step*.64),
                        (lo, hi), (str(i*2), str(i*2+1)), name)
            text = self._text("volumeAxis", lo=round(lo*100), hi=round(hi*100))
            label(p, QRectF(x+w-80, y, 80, step), text, "medical.muted", "sm", align=_RIGHT)
            y += step
        if rect.bottom()-y >= 30:
            self._button(p, QRectF(x, rect.bottom()-min(42., rect.bottom()-y), w, 30),
                         "volumeTransfer", self._text("volumeTransfer"))
